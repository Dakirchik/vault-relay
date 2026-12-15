import json
from pathlib import Path
import pytest
from vault_relay import restore as r


def storage(root, files):
    path = root/"DAKIR-Relay/v2/obsidian/main"
    for name,data in files.items():
        dest = path/"files"/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    index = {name:r.relay.revision(r.relay.digest(data),None) for name,data in files.items()}
    (path/"index.json").write_text(json.dumps(index),encoding="utf8")
    return path


def test_discovery(tmp_path):
    a,b = tmp_path/"Yandex.Disk",tmp_path/"usb"
    paths = [storage(root,{"demo":b"x"}) for root in (a,b)]
    assert r.discover([a,a/"DAKIR-Relay",tmp_path/"offline",b])==paths
    copy = r.Copy(paths[0])
    (paths[0]/"files/demo").write_bytes(b"edited")
    with pytest.raises(ValueError):
        copy.read("demo")
    with pytest.raises(ValueError):
        copy.separate(paths[0]/"files")


from vault_relay import menu as app
import io


def test_restore_selection(tmp_path,monkeypatch):
    vault = tmp_path/"vault"
    local = vault/".obsidian"
    local.mkdir(parents=True)
    enabled = local/"community-plugins.json"
    enabled.write_bytes(b'["local","remotely-save"]')
    files = {".obsidian/community-plugins.json":b'["alpha","beta","remotely-save"]',"note.md":b"keep"}
    for key in ["alpha","beta","remotely-save"]:
        base = ".obsidian/plugins/"+key+"/"
        files[base+"manifest.json"]=json.dumps({"id":key}).encode()
        files[base+"main.js"]=b"new"
        files[base+"data.json"]=b"{}"
    disk = tmp_path/"usb"
    folder = storage(disk,files)
    old = local/"plugins/alpha/main.js"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"old")
    monkeypatch.setattr(app,"CONFIG",tmp_path/"prefs/app.json")
    monkeypatch.setattr(app,"discover",lambda:[str(vault)])
    monkeypatch.setattr(r,"drives",lambda:[disk])
    for end in [
        ["esc", "backspace", "left", "esc"],
        ["backspace", "left", "enter", "enter", "down", "enter", "enter", "down", "down", "enter", "enter"],
    ]:
        keys=["enter","enter","down","space","enter",*end]
        term=app.Term(keys=keys,out=io.StringIO(),size=(112,35))
        app.restore_here(term,app.load())
        if end[0] == "esc":
            assert old.read_bytes()==b"old" and not app.CONFIG.parent.exists()
    assert old.read_bytes()==b"new"
    assert (old.parent/"data.json").exists()
    assert json.loads(enabled.read_bytes())==["local","remotely-save","alpha"]
    assert not (local/"plugins/beta").exists() and not (local/"plugins/remotely-save").exists()
    assert not (vault/"note.md").exists()
    assert next(app.CONFIG.parent.rglob("main.js")).read_bytes()==b"old"
    assert not r.prepare(r.Copy(folder),vault,app.CONFIG.parent,["Плагин · alpha"]).pending
