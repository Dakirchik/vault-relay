"""Manual GitHub release check and confirmed package removal."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.request
import webbrowser
from . import __version__

REPO = "vault-relay"
LATEST = "https://github.com/Dakirchik/" + REPO + "/releases/latest"


def latest():
    request = urllib.request.Request(
        "https://api.github.com/repos/Dakirchik/" + REPO + "/releases/latest",
        headers={"User-Agent": "DAKIR-" + REPO, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=10) as response:
        tag = json.load(response)["tag_name"]
    if not isinstance(tag, str) or not re.fullmatch(r"v?\d+\.\d+\.\d+", tag):
        raise ValueError("Invalid version")
    version = tag.lstrip("v")
    return version, tuple(map(int,version.split("."))) > tuple(map(int,__version__.split(".")))


def open_page():
    return webbrowser.open(LATEST)


def remove_portable(root):
    """Only delete exact, unchanged program files from an extracted package."""
    import hashlib
    root = root.resolve()
    manifest = root/"program-files.json"
    if (root/".git").exists() or not manifest.is_file() or manifest.is_symlink():
        raise ValueError("Это исходники или неполная сборка. Смотрите раздел удаления в README.")
    from .relay import checked
    records=json.loads(manifest.read_bytes())
    allowed={"build_release.py","Start.cmd","StartRelay.cmd","StartRelay.py","pyproject.toml","LICENSE","NOTICE.txt",
             "README.md","RELEASE.md","CHANGELOG.md","RELAY.ru.md",".gitignore",".gitattributes"}
    files=[]
    for name,sha in records.items():
        if name not in allowed and name.split("/")[0] not in {"vault_relay","nova","docs","tests",".github"}:
            raise ValueError("Неверный список файлов программы")
        path=checked(root,name)
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==sha:
            files.append(path)
    for path in sorted(files,key=lambda p:p.suffix==".cmd"):
        path.unlink()
    manifest.unlink()
    for folder in sorted({p for f in files for p in f.parents if root in p.parents},key=lambda p:-len(p.parts)):
        try:
            folder.rmdir()
        except OSError:
            pass
    return len(files)
