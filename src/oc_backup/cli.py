from __future__ import annotations

import fnmatch
import hashlib
import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List

import click

CONFIG_DIR = Path.home() / ".config" / "oc-backup"
CONFIG_PATH = CONFIG_DIR / "config.json"
REPO_BASE_DIR = CONFIG_DIR / "repos"
DEFAULT_OPENCLAW_PATH = Path.home() / ".openclaw"
GLOBAL_IGNORE_PATH = CONFIG_DIR / "ignore"
LOCAL_IGNORE_FILENAME = ".ocbackupignore"
DEFAULT_GLOBAL_IGNORE_CONTENT = """.git/
__pycache__/
*.pyc
.DS_Store
node_modules/
.venv/
venv/
"""


class OCBackupError(RuntimeError):
    """Domain error for user-facing CLI failures."""


@dataclass
class Config:
    repo: str
    openclaw_path: Path
    repo_path: Path

    def to_dict(self) -> dict:
        return {
            "repo": self.repo,
            "openclaw_path": str(self.openclaw_path),
            "repo_path": str(self.repo_path),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Config":
        return cls(
            repo=data["repo"],
            openclaw_path=Path(data["openclaw_path"]).expanduser(),
            repo_path=Path(data["repo_path"]).expanduser(),
        )


def _is_network_error(message: str) -> bool:
    msg = (message or "").lower()
    keywords = [
        "could not resolve host",
        "failed to connect",
        "connection timed out",
        "network is unreachable",
        "connection refused",
        "unable to access",
        "couldn't connect to server",
        "operation timed out",
    ]
    return any(k in msg for k in keywords)


def _run_git(args: List[str], cwd: Path) -> str:
    """Run a git command and return stripped stdout; empty output returns an empty string."""
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if proc.returncode != 0:
        err = (proc.stderr or "").strip()
        if args and args[0] in {"push", "pull"} and _is_network_error(err):
            raise OCBackupError(
                f"git {' '.join(args)} 网络错误: {err}\n请检查网络连接或仓库地址"
            )
        raise OCBackupError(f"git {' '.join(args)} failed: {err}")
    return proc.stdout.strip()


def _git_pull_if_possible(repo_path: Path) -> None:
    if not _repo_has_commit(repo_path):
        return

    proc = subprocess.run(
        ["git", "pull", "--rebase"],
        cwd=str(repo_path),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if proc.returncode == 0:
        return

    err = (proc.stderr or "").strip()
    tolerable = [
        "no such ref was fetched",
        "couldn't find remote ref",
        "There is no tracking information for the current branch",
        "You asked to pull from the remote",
    ]
    if any(t.lower() in err.lower() for t in tolerable):
        return
    if _is_network_error(err):
        raise OCBackupError(f"git pull --rebase 网络错误: {err}\n请检查网络连接或仓库地址")
    raise OCBackupError(f"git pull --rebase failed: {err}")


def _repo_dirname(repo: str) -> str:
    name = repo.rstrip("/").split("/")[-1]
    if name.endswith(".git"):
        name = name[:-4]
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return safe or "repo"


def _ensure_config_loaded() -> Config:
    if not CONFIG_PATH.exists():
        raise OCBackupError("未初始化，请先执行: oc-backup init <repo>")
    data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    cfg = Config.from_dict(data)
    if not cfg.repo_path.exists():
        raise OCBackupError(f"仓库目录不存在: {cfg.repo_path}，请重新执行 init")
    return cfg


def _save_config(cfg: Config) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")


def _ensure_global_ignore_file() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if not GLOBAL_IGNORE_PATH.exists():
        GLOBAL_IGNORE_PATH.write_text(DEFAULT_GLOBAL_IGNORE_CONTENT, encoding="utf-8")


def _configure_git_identity(repo_path: Path) -> None:
    _run_git(["config", "user.email", "oc-backup@local"], cwd=repo_path)
    _run_git(["config", "user.name", "OpenClaw Backup"], cwd=repo_path)


def _repo_has_commit(repo_path: Path) -> bool:
    proc = subprocess.run(
        ["git", "rev-parse", "--verify", "HEAD"],
        cwd=str(repo_path),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return proc.returncode == 0


def _scan_agents(openclaw_path: Path) -> list[str]:
    if not openclaw_path.exists():
        return []

    candidates = []
    default_workspace = openclaw_path / "workspace"
    if default_workspace.is_dir():
        candidates.append("workspace")

    for p in sorted(openclaw_path.glob("workspace-*")):
        if p.is_dir():
            candidates.append(p.name)

    return candidates


def _resolve_agents(requested: Iterable[str], available: list[str]) -> list[str]:
    requested = list(requested)
    if not requested:
        return available

    available_set = set(available)
    missing = [a for a in requested if a not in available_set]
    if missing:
        raise OCBackupError(f"未找到 agents: {', '.join(missing)}")
    return requested


def _load_ignore_patterns(workspace_dir: Path) -> list[str]:
    patterns: list[str] = []
    for p in [GLOBAL_IGNORE_PATH, workspace_dir / LOCAL_IGNORE_FILENAME]:
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            raw = line.strip()
            if not raw or raw.startswith("#"):
                continue
            patterns.append(raw)
    return patterns


def _is_ignored(rel_path: Path, is_dir: bool, patterns: list[str]) -> bool:
    rel = rel_path.as_posix()
    name = rel_path.name
    for pat in patterns:
        if pat.endswith("/"):
            base = pat.rstrip("/")
            if rel == base or rel.startswith(base + "/"):
                return True
            continue

        if "/" in pat:
            if fnmatch.fnmatch(rel, pat):
                return True
        else:
            if fnmatch.fnmatch(name, pat):
                return True
            if is_dir and name == pat:
                return True
    return False


def _collect_snapshot(root: Path, patterns: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    if not root.exists():
        return out

    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if _is_ignored(rel, p.is_dir(), patterns):
            continue
        if p.is_file():
            digest = hashlib.sha1(p.read_bytes()).hexdigest()
            out[rel.as_posix()] = digest
    return out


def _plan_changes(src_root: Path, dst_root: Path, patterns: list[str]) -> list[tuple[str, str]]:
    src = _collect_snapshot(src_root, patterns)
    dst = _collect_snapshot(dst_root, patterns)
    changes: list[tuple[str, str]] = []

    for f in sorted(src.keys() - dst.keys()):
        changes.append(("新增", f))
    for f in sorted(src.keys() & dst.keys()):
        if src[f] != dst[f]:
            changes.append(("修改", f))
    for f in sorted(dst.keys() - src.keys()):
        changes.append(("删除", f))
    return changes


def _copy_filtered(src: Path, dst: Path, patterns: list[str]) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True, exist_ok=True)

    if not src.exists():
        return

    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if _is_ignored(rel, p.is_dir(), patterns):
            continue
        target = dst / rel
        if p.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif p.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, target)


def _format_change_lines(changes: list[tuple[str, str]]) -> list[str]:
    if not changes:
        return ["  (无变更)"]
    return [f"  {op}: {path}" for op, path in changes]


def _detect_pull_conflicts(
    selected: list[str],
    repo_agents_dir: Path,
    local_base_dir: Path,
    force: bool,
) -> None:
    risks: list[str] = []
    for name in selected:
        src = repo_agents_dir / name
        dst = local_base_dir / name
        patterns = _load_ignore_patterns(dst)
        changes = _plan_changes(src, dst, patterns)
        if changes:
            risks.extend([f"{name} -> {op}: {path}" for op, path in changes])

    if not risks:
        return

    if force:
        click.echo("检测到本地修改（将被覆盖）:")
        for r in risks:
            click.echo(f"- {r}")
        ok = click.confirm("已指定 --force，确认继续覆盖吗？", default=False)
        if not ok:
            raise OCBackupError("已取消 pull")
        return

    detail = "\n".join([f"- {r}" for r in risks[:20]])
    suffix = "" if len(risks) <= 20 else f"\n... 还有 {len(risks)-20} 项"
    raise OCBackupError(
        "检测到本地修改，存在覆盖风险：\n"
        f"{detail}{suffix}\n"
        "请先用 push 备份，或使用 --force 强制覆盖"
    )


@click.group()
def cli() -> None:
    """Backup and restore OpenClaw agent workspaces."""


@cli.command()
@click.argument("repo")
@click.option("--path", "openclaw_path", type=click.Path(path_type=Path), default=DEFAULT_OPENCLAW_PATH)
def init(repo: str, openclaw_path: Path) -> None:
    """初始化配置并准备 GitHub 仓库。"""
    openclaw_path = openclaw_path.expanduser().resolve()
    if not openclaw_path.exists():
        raise click.ClickException(f"OpenClaw 路径不存在: {openclaw_path}")

    _ensure_global_ignore_file()

    REPO_BASE_DIR.mkdir(parents=True, exist_ok=True)
    repo_path = REPO_BASE_DIR / _repo_dirname(repo)

    if repo_path.exists() and (repo_path / ".git").exists():
        _run_git(["remote", "set-url", "origin", repo], cwd=repo_path)
    elif repo_path.exists() and not (repo_path / ".git").exists():
        raise click.ClickException(f"目录已存在但不是 Git 仓库: {repo_path}")
    else:
        _run_git(["clone", repo, str(repo_path)], cwd=REPO_BASE_DIR)

    _configure_git_identity(repo_path)

    cfg = Config(repo=repo, openclaw_path=openclaw_path, repo_path=repo_path)
    _save_config(cfg)
    click.echo(f"初始化完成: {CONFIG_PATH}")
    click.echo(f"仓库目录: {repo_path}")


@cli.command(name="list")
def list_agents() -> None:
    """列出可备份 agents(workspaces)。"""
    cfg = _ensure_config_loaded()
    agents = _scan_agents(cfg.openclaw_path)
    if not agents:
        click.echo("未发现可备份 workspace")
        return

    for a in agents:
        click.echo(a)


@cli.command()
@click.argument("agents", nargs=-1)
@click.option("--dry-run", is_flag=True, help="仅预览变更，不执行 git/文件写入")
def push(agents: tuple[str, ...], dry_run: bool) -> None:
    """将指定 agents 备份到仓库并推送。"""
    cfg = _ensure_config_loaded()

    available = _scan_agents(cfg.openclaw_path)
    selected = _resolve_agents(agents, available)
    if not selected:
        click.echo("无可推送 agent")
        return

    repo_agents_dir = cfg.repo_path / "agents"
    repo_agents_dir.mkdir(parents=True, exist_ok=True)

    all_changes: list[tuple[str, str, str]] = []
    for name in selected:
        src = cfg.openclaw_path / name
        dst = repo_agents_dir / name
        patterns = _load_ignore_patterns(src)
        changes = _plan_changes(src, dst, patterns)
        for op, path in changes:
            all_changes.append((name, op, path))

    if dry_run:
        click.echo("[dry-run] push 变更预览:")
        if not all_changes:
            click.echo("  (无变更)")
            return
        for name in selected:
            click.echo(f"- {name}")
            lines = _format_change_lines([(op, p) for n, op, p in all_changes if n == name])
            for line in lines:
                click.echo(line)
        return

    _git_pull_if_possible(cfg.repo_path)

    for name in selected:
        src = cfg.openclaw_path / name
        dst = repo_agents_dir / name
        patterns = _load_ignore_patterns(src)
        _copy_filtered(src, dst, patterns)
        click.echo(f"已同步到仓库: {name}")

    _run_git(["add", "agents"], cwd=cfg.repo_path)

    status = _run_git(["status", "--porcelain"], cwd=cfg.repo_path)
    if not status:
        click.echo("无变更需要推送，跳过 commit")
        return

    _run_git(["commit", "-m", "chore: backup OpenClaw agents"], cwd=cfg.repo_path)
    _run_git(["push"], cwd=cfg.repo_path)
    click.echo("push 完成")


@cli.command()
@click.argument("agents", nargs=-1)
@click.option("--dry-run", is_flag=True, help="仅预览变更，不执行 git/文件写入")
@click.option("--force", is_flag=True, help="检测到本地修改时强制覆盖（危险）")
def pull(agents: tuple[str, ...], dry_run: bool, force: bool) -> None:
    """从仓库拉取指定 agents 并覆盖本地。"""
    cfg = _ensure_config_loaded()

    repo_agents_dir = cfg.repo_path / "agents"
    repo_available = []
    if repo_agents_dir.exists():
        repo_available = sorted([p.name for p in repo_agents_dir.iterdir() if p.is_dir()])

    selected = _resolve_agents(agents, repo_available)
    if not selected:
        click.echo("仓库中无可拉取 agent")
        return

    if dry_run:
        click.echo("[dry-run] pull 变更预览:")
        for name in selected:
            src = repo_agents_dir / name
            dst = cfg.openclaw_path / name
            patterns = _load_ignore_patterns(dst)
            changes = _plan_changes(src, dst, patterns)
            click.echo(f"- {name}")
            for line in _format_change_lines(changes):
                click.echo(line)
        return

    _git_pull_if_possible(cfg.repo_path)

    cfg.openclaw_path.mkdir(parents=True, exist_ok=True)
    _detect_pull_conflicts(selected, repo_agents_dir, cfg.openclaw_path, force)

    for name in selected:
        src = repo_agents_dir / name
        dst = cfg.openclaw_path / name
        patterns = _load_ignore_patterns(dst)
        _copy_filtered(src, dst, patterns)
        click.echo(f"已恢复到本地: {name}")

    click.echo("pull 完成")


def main() -> None:
    try:
        cli(standalone_mode=False)
    except OCBackupError as e:
        raise click.ClickException(str(e)) from e
    except click.ClickException:
        raise


if __name__ == "__main__":
    main()
