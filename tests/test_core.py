import subprocess
from pathlib import Path

import click
import pytest

from oc_backup import cli


def test_is_ignored_patterns():
    pats = ["*.pyc", "a/b.txt", "cache/"]
    assert cli._is_ignored(Path("x.pyc"), False, pats)
    assert cli._is_ignored(Path("a/b.txt"), False, pats)
    assert cli._is_ignored(Path("cache"), True, pats)
    assert cli._is_ignored(Path("cache/x.txt"), False, pats)
    assert not cli._is_ignored(Path("keep.txt"), False, pats)


def test_plan_changes(tmp_path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    (src / "a.txt").write_text("1", encoding="utf-8")
    (src / "b.txt").write_text("2", encoding="utf-8")
    (dst / "b.txt").write_text("old", encoding="utf-8")
    (dst / "c.txt").write_text("3", encoding="utf-8")

    changes = cli._plan_changes(src, dst, [])
    assert ("新增", "a.txt") in changes
    assert ("修改", "b.txt") in changes
    assert ("删除", "c.txt") in changes


def test_copy_filtered(tmp_path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    (src / "ok.txt").write_text("ok", encoding="utf-8")
    (src / "x.secret").write_text("secret", encoding="utf-8")

    cli._copy_filtered(src, dst, ["*.secret"])
    assert (dst / "ok.txt").exists()
    assert not (dst / "x.secret").exists()


def test_git_pull_tolerable(monkeypatch, tmp_path):
    class P:
        returncode = 1
        stderr = "There is no tracking information for the current branch"

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: P())
    cli._git_pull_if_possible(tmp_path)


def test_git_pull_raises(monkeypatch, tmp_path):
    class P:
        returncode = 1
        stderr = "fatal"

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: P())
    with pytest.raises(cli.OCBackupError):
        cli._git_pull_if_possible(tmp_path)


def test_main_wraps_error(monkeypatch):
    def boom(*args, **kwargs):
        raise cli.OCBackupError("x")

    monkeypatch.setattr(cli, "cli", boom)
    with pytest.raises(click.ClickException):
        cli.main()
