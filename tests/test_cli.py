import json

from click.testing import CliRunner

from oc_backup.cli import cli


def _setup_layout(tmp_path):
    openclaw = tmp_path / "openclaw"
    repo = tmp_path / "repo"
    (openclaw / "workspace").mkdir(parents=True)
    (repo / "agents" / "workspace").mkdir(parents=True)
    return openclaw, repo


def _patch_cfg(monkeypatch, tmp_path, openclaw, repo):
    from oc_backup import cli as m

    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    monkeypatch.setattr(m, "CONFIG_DIR", cfg_dir)
    monkeypatch.setattr(m, "CONFIG_PATH", cfg_dir / "config.json")
    monkeypatch.setattr(m, "GLOBAL_IGNORE_PATH", cfg_dir / "ignore")

    data = {"repo": "git@github.com:foo/bar.git", "openclaw_path": str(openclaw), "repo_path": str(repo)}
    (cfg_dir / "config.json").write_text(json.dumps(data), encoding="utf-8")


def test_push_dry_run_shows_changes_and_no_git(monkeypatch, tmp_path):
    openclaw, repo = _setup_layout(tmp_path)
    _patch_cfg(monkeypatch, tmp_path, openclaw, repo)
    (openclaw / "workspace" / "SOUL.md").write_text("new", encoding="utf-8")

    called = []

    def fake_run_git(args, cwd):
        called.append(args)
        return ""

    monkeypatch.setattr("oc_backup.cli._run_git", fake_run_git)
    monkeypatch.setattr("oc_backup.cli._git_pull_if_possible", lambda _: called.append(["pull"]))

    r = CliRunner().invoke(cli, ["push", "--dry-run", "workspace"])
    assert r.exit_code == 0
    assert "[dry-run] push 变更预览" in r.output
    assert "新增: SOUL.md" in r.output
    assert called == []


def test_pull_conflict_blocks_without_force(monkeypatch, tmp_path):
    openclaw, repo = _setup_layout(tmp_path)
    _patch_cfg(monkeypatch, tmp_path, openclaw, repo)
    (repo / "agents" / "workspace" / "SOUL.md").write_text("remote", encoding="utf-8")
    (openclaw / "workspace" / "SOUL.md").write_text("local", encoding="utf-8")

    monkeypatch.setattr("oc_backup.cli._git_pull_if_possible", lambda _: None)

    r = CliRunner().invoke(cli, ["pull", "workspace"])
    assert r.exit_code != 0
    assert r.exception is not None
    msg = str(r.exception)
    assert "检测到本地修改" in msg
    assert "请先用 push 备份" in msg


def test_pull_force_with_confirm_yes(monkeypatch, tmp_path):
    openclaw, repo = _setup_layout(tmp_path)
    _patch_cfg(monkeypatch, tmp_path, openclaw, repo)
    (repo / "agents" / "workspace" / "SOUL.md").write_text("remote", encoding="utf-8")
    (openclaw / "workspace" / "SOUL.md").write_text("local", encoding="utf-8")

    monkeypatch.setattr("oc_backup.cli._git_pull_if_possible", lambda _: None)

    r = CliRunner().invoke(cli, ["pull", "--force", "workspace"], input="y\n")
    assert r.exit_code == 0
    assert "pull 完成" in r.output
    assert (openclaw / "workspace" / "SOUL.md").read_text(encoding="utf-8") == "remote"
