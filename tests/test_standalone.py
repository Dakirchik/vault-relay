from pathlib import Path
import json
import StartRelay as app


def test_menu_no_wizard(tmp_path,monkeypatch,capsys):
    monkeypatch.setattr(app,"CONFIG",tmp_path/"settings.json")
    monkeypatch.setattr(app,"discover",lambda:[])
    answers=iter(["6","0"])
    monkeypatch.setattr("builtins.input",lambda _:next(answers))
    app.start()
    assert "Пробный запуск" in capsys.readouterr().out
    assert not app.CONFIG.exists()


def test_saved_settings(tmp_path,monkeypatch,capsys):
    disk=tmp_path/"drive"
    vault=tmp_path/"vault"
    disk.mkdir()
    vault.mkdir()
    (vault/"demo.md").write_text("test")
    monkeypatch.setattr(app,"CONFIG",tmp_path/"settings"/"vault-relay.json")
    app.save(dict(vault=str(vault),root=str(disk),channel="main",extra=[],kind="1",mode="notes"))
    answers=iter(["2","","1","1","","3","4","1","0","0"])
    monkeypatch.setattr("builtins.input",lambda _:next(answers))
    app.start()
    assert "Синхронизация завершена" in capsys.readouterr().out
    assert not app.roots(app.load())
    assert (disk/"DAKIR-Relay/v2/obsidian/main/files/demo.md").read_text()=="test"


def test_redirected_help_uses_utf8():
    import os
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-m", "vault_relay", "--help"],
        env=dict(os.environ, PYTHONIOENCODING="cp1252"),
        capture_output=True, check=True,
    )
    assert "Яндекс Диска" in result.stdout.decode("utf-8")
