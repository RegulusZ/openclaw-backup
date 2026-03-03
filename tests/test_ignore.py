from oc_backup import cli


def test_ignore_patterns_global_and_local(tmp_path, monkeypatch):
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    global_ignore = cfg_dir / "ignore"
    global_ignore.write_text("USER.md\n*.secret\n", encoding="utf-8")
    monkeypatch.setattr(cli, "GLOBAL_IGNORE_PATH", global_ignore)

    ws = tmp_path / "workspace"
    ws.mkdir()
    (ws / ".ocbackupignore").write_text("__pycache__/\n", encoding="utf-8")

    patterns = cli._load_ignore_patterns(ws)
    assert "USER.md" in patterns
    assert "*.secret" in patterns
    assert "__pycache__/" in patterns


def test_snapshot_respects_ignore(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "USER.md").write_text("x", encoding="utf-8")
    (src / "ok.txt").write_text("x", encoding="utf-8")
    (src / "tmp.secret").write_text("x", encoding="utf-8")
    (src / "__pycache__").mkdir()
    (src / "__pycache__" / "a.pyc").write_text("x", encoding="utf-8")

    snap = cli._collect_snapshot(src, ["USER.md", "*.secret", "__pycache__/"])
    assert "ok.txt" in snap
    assert "USER.md" not in snap
    assert "tmp.secret" not in snap
    assert "__pycache__/a.pyc" not in snap
