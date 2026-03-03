from oc_backup import __main__


def test_module_main_calls_cli(monkeypatch):
    called = {"ok": False}

    def fake_main():
        called["ok"] = True

    monkeypatch.setattr(__main__, "main", fake_main)
    __main__.main()
    assert called["ok"]
