from oc_backup import cli


def test_scan_agents(tmp_path):
    (tmp_path / "workspace").mkdir()
    (tmp_path / "workspace-coder").mkdir()
    (tmp_path / "workspace-foo").mkdir()
    (tmp_path / "not-agent").mkdir()

    got = cli._scan_agents(tmp_path)
    assert got == ["workspace", "workspace-coder", "workspace-foo"]


def test_resolve_agents():
    available = ["workspace", "workspace-coder"]
    assert cli._resolve_agents([], available) == available
    assert cli._resolve_agents(["workspace"], available) == ["workspace"]
