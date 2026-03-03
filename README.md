# openclaw-backup

`openclaw-backup` 是一个用于备份/恢复 OpenClaw agents(workspaces) 到 GitHub 的 Python CLI。

## 功能

- `oc-backup init <repo> [--path <dir>]`
- `oc-backup list`
- `oc-backup push [agents...] [--dry-run]`
- `oc-backup pull [agents...] [--dry-run] [--force]`

## 新增能力（PR#2）

### 1) `--dry-run` 预览模式

- `push --dry-run`：预览将同步到仓库的文件变更（新增/修改/删除），不执行任何 git 或写入操作。
- `pull --dry-run`：预览将覆盖到本地的文件变更（新增/修改/删除），不执行实际覆盖。

示例：

```bash
oc-backup push --dry-run
oc-backup pull --dry-run workspace-coder
```

### 2) pull 冲突保护 + `--force`

- `pull` 默认会检查本地 workspace 与仓库快照差异。
- 若检测到本地改动风险，会中止并提示先 `push` 备份。
- 可通过 `--force` 强制覆盖，但会二次确认。

### 3) `.ocbackupignore` 忽略规则

支持两级忽略（语法接近 `.gitignore` 的 glob）：

- 全局：`~/.config/oc-backup/ignore`
- 局部：`<workspace>/.ocbackupignore`

示例：

```text
# 忽略敏感信息
USER.md
IDENTITY.md
*.secret

# 忽略临时文件
__pycache__/
*.pyc
.agent-logs/
```

> 忽略规则会影响：变更预览、push/pull 文件同步。

## 安装与运行

推荐使用 editable 安装（无需手动设置 `PYTHONPATH`）：

```bash
cd ~/projects/openclaw-backup
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

安装后可直接使用命令：

```bash
oc-backup init <github_repo_url>
oc-backup list
oc-backup push
oc-backup pull
```

## 测试

```bash
cd ~/projects/openclaw-backup
source .venv/bin/activate
pytest -q tests/
```

测试目录：

```text
tests/
├── test_config.py
├── test_workspace.py
├── test_ignore.py
└── test_cli.py
```

## 配置文件

默认写入：`~/.config/oc-backup/config.json`

```json
{
  "repo": "git@github.com:your-org/your-repo.git",
  "openclaw_path": "/home/you/.openclaw",
  "repo_path": "/home/you/.config/oc-backup/repos/your-repo"
}
```
