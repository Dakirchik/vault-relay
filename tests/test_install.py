import os
import subprocess
import sys
import pytest


@pytest.mark.skipif(sys.platform != "win32", reason="Windows command")
def test_private_python(tmp_path, monkeypatch):
    import install
    root = tmp_path/"Моя папка"/"vault-relay"
    paths = []
    monkeypatch.setattr(install,"edit_path",lambda folder,add: paths.append((folder,add)))
    monkeypatch.setenv("LOCALAPPDATA", str(root.parent))
    monkeypatch.setenv("PATH", str(root/"bin")+os.pathsep+os.environ["PATH"])
    for _ in range(2):
        install.install(root)
        result = subprocess.run(["cmd.exe","/d","/c","vault-relay --version"],cwd=tmp_path,
                                capture_output=True,check=True)
        assert b"Vault Relay" in result.stdout
        assert subprocess.run(["cmd.exe","/d","/c","vault-relay --help"],cwd=tmp_path,
                              capture_output=True).returncode == 0
    note = root/"test.md"
    note.write_text("test")
    with pytest.raises(ValueError):
        install.install(root)
    install.uninstall(root)
    assert note.read_text() == "test" and not (root/"venv").exists()
    assert paths[-1] == (root/"bin",False)
