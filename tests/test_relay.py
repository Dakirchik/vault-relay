from pathlib import Path
import os, subprocess, json, shutil, uuid
import pytest
pytest.importorskip("cryptography")
from vault_relay.__main__ import main as vault

@pytest.fixture(autouse=True)
def setup(tmp_path,monkeypatch):
    monkeypatch.setenv("DAKIR_RELAY_PASSWORD","temporarytest012345")
    monkeypatch.setenv("SKILLPANTRY_HOME",str(tmp_path/"pantry"))
    for name in "a b disk usb".split():
        (tmp_path/name).mkdir()

def test_dual(tmp_path):
    p=tmp_path
    def sync(pc, *args):
        return vault([str(p/pc),"--state",str(p/"local"),"--store",str(p/"disk"),"--mirror",str(p/"usb"),*args])
    n=Path(".obsidian/plugins/quick-leaf/data.json")
    f=p/"a"/n
    f.parent.mkdir(parents=True)
    f.write_text("hiddencontent")
    (f.parent/"main.js").write_text("code")
    (p/"a/note.md").write_text("private")
    (p/"a/.obsidian/workspace.json").write_text("{}")
    (p/"a/.obsidian/plugins/remotely-save").mkdir()
    (p/"a/.obsidian/plugins/remotely-save/data.json").write_text("private")
    assert sync("a")==0 and not list((p/"disk").iterdir())
    assert sync("a","--apply")==0
    assert all(b"hiddencontent" not in x.read_bytes() for x in (p/"disk").rglob("*") if x.is_file())
    assert sync("b","--apply")==0
    g=p/"b"/n
    assert g.read_text()=="hiddencontent" and (g.parent/"main.js").exists()
    assert not (p/"b/note.md").exists() and not (p/"b/.obsidian/plugins/remotely-save/data.json").exists()
    (p/"usb").rename(p/"off")
    f.write_text("A2")
    assert sync("a","--apply")==0
    (p/"off").rename(p/"usb")
    (p/"disk").rename(p/"off")
    g.write_text("B2")
    assert sync("b","--apply")==0
    (p/"off").rename(p/"disk")
    assert sync("a","--apply")==1 and f.read_text()=="A2"
    assert sync("a","--apply","--keep-local",n.as_posix())==0
    assert sync("b","--apply")==0 and g.read_text()=="A2"
    assert {x.name for x in (p/"usb").rglob("*")}=={x.name for x in (p/"disk").rglob("*")}
    os.environ["DAKIR_RELAY_PASSWORD"]="incorrectpassword"
    assert sync("a","--apply")==2

def test_four_stores(tmp_path):
    p=tmp_path
    for extra in ("drive2","drive3"):
        (p/extra).mkdir()
    def sync(pc, *dirs):
        flags = [x for d in dirs[1:] for x in ("--mirror",str(p/d))]
        return vault([str(p/pc),"--state",str(p/"local"),"--store",str(p/dirs[0]),*flags,"--mode","notes","--apply"])
    dirs=["disk","usb","drive2","drive3"]
    (p/"a/brand.md").write_text("first")
    assert sync("a",*dirs)==0
    assert sync("b","drive3")==0
    (p/"b/brand.md").write_text("second")
    assert sync("b","drive3")==0
    assert sync("a",*dirs)==0
    assert (p/"a/brand.md").read_text()=="second"
    for d in dirs:
        assert {f.name:f.read_bytes() for f in (p/d).rglob("*") if f.is_file()}=={f.name:f.read_bytes() for f in (p/"disk").rglob("*") if f.is_file()}
    blob=next((p/"usb").rglob("*.bin"))
    blob.write_bytes(b"tamper")
    assert sync("a",*dirs)==2
    assert sync("b","disk","disk")==2

def test_git(tmp_path):
    p=tmp_path
    def git(*args):
        subprocess.run(["git",*args],cwd=p,check=True)
    os.environ.update(GIT_AUTHOR_NAME="Test",GIT_AUTHOR_EMAIL="test@example.org",GIT_COMMITTER_NAME="Test",GIT_COMMITTER_EMAIL="test@example.org")
    git("init","--bare","server")
    git("clone","server","repo1")
    git("-C","repo1","commit","--allow-empty","-m","init")
    git("-C","repo1","push","-u","origin","HEAD")
    git("clone","server","repo2")
    (p/"a/test.md").write_text("ok")
    for pc,repo in [("a","repo1"),("b","repo2")]:
        assert vault([str(p/pc),"--git",str(p/repo),"--state",str(p/"local"),"--apply","--mode","all"])==0
    assert (p/"b/test.md").read_text()=="ok"
    (p/"b/test.md").write_text("back")
    for pc,repo in [("b","repo2"),("a","repo1")]:
        assert vault([str(p/pc),"--git",str(p/repo),"--state",str(p/"local"),"--apply","--mode","all"])==0
    assert (p/"a/test.md").read_text()=="back"
