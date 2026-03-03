from pathlib import Path

from oc_backup import cli


def test_config_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "CONFIG_DIR", tmp_path / "cfg")
    monkeypatch.setattr(cli, "CONFIG_PATH", (tmp_path / "cfg" / "config.json"))

    repo = tmp_path / "repo"
    repo.mkdir()
    cfg = cli.Config(repo="git@github.com:a/b.git", openclaw_path=Path("/tmp/openclaw"), repo_path=repo)
    cli._save_config(cfg)

    loaded = cli._ensure_config_loaded()
    assert loaded.repo == cfg.repo
    assert loaded.openclaw_path == cfg.openclaw_path
    assert loaded.repo_path == cfg.repo_path


def test_repo_dirname():
    assert cli._repo_dirname("git@github.com:foo/bar.git") == "bar"
    assert cli._repo_dirname("https://github.com/foo/x y.git") == "x_y"
