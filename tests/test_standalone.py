from pathlib import Path
import json
from vault_relay import menu as app
import io


def test_menu_no_wizard(tmp_path,monkeypatch,capsys):
    monkeypatch.setattr(app,"CONFIG",tmp_path/"settings.json")
    monkeypatch.setattr(app,"discover",lambda:[])
    term=app.Term(keys=["down","esc"],out=io.StringIO(),size=(112,35))
    app.start(term)
    assert "Пробный запуск" in term.out.getvalue()
    assert not app.CONFIG.exists()


def test_saved_settings(tmp_path,monkeypatch,capsys):
    disk=tmp_path/"drive"
    vault=tmp_path/"vault"
    disk.mkdir()
    vault.mkdir()
    (vault/"demo.md").write_text("test")
    monkeypatch.setattr(app,"CONFIG",tmp_path/"settings"/"vault-relay.json")
    app.save(dict(vault=str(vault),root=str(disk),channel="main",extra=[],kind="1",mode="notes"))
    keys=["down","enter","enter","up","enter","enter","down","enter","enter",
          *(["down"]*4),"enter",*(["down"]*4),"enter","enter","down","enter","esc","esc"]
    term=app.Term(keys=keys,out=io.StringIO(),size=(112,35))
    app.start(term)
    assert "Синхронизация завершена" in term.out.getvalue()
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
