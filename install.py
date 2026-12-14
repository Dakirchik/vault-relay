"""Per-user Windows install. No pip or network required."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import stat
import sys
import venv

SOURCE = Path(__file__).resolve().parent
SHIM = "bin/vault-relay.cmd"
MANIFEST = "vault-install.json"


def edit_path(directory, add):
    import winreg
    import ctypes
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
        try:
            old, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            old, kind = "", winreg.REG_EXPAND_SZ
        parts = old.split(";") if old else []
        rest = [p for p in parts if os.path.normcase(p.rstrip("\\")) != os.path.normcase(str(directory))]
        if add and rest != parts:
            return
        if add:
            rest.append(str(directory))
        if rest != parts:
            winreg.SetValueEx(key, "Path", 0, kind, ";".join(rest))
    ctypes.windll.user32.SendMessageTimeoutW(65535, 26, 0, "Environment", 2, 1000, None)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check_tree(root):
    for p in [root, *root.rglob("*")]:
        if getattr(p.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"Недопустимая ссылка {p}")


def managed(root):
    check_tree(root)
    manifest = root / MANIFEST
    if not manifest.is_file():
        raise ValueError(f"Папка занята, проверьте {root}")
    hashes = json.loads(manifest.read_bytes())
    if SHIM not in hashes or "install.py" not in hashes:
        raise ValueError("Повреждён список файлов установки")
    return [p for p in root.rglob("*") if p.is_file()
            and digest(p) == hashes.get(p.relative_to(root).as_posix())]


def uninstall(root):
    files = managed(root)
    edit_path(root / "bin", False)
    for p in files:
        p.unlink()
    (root / MANIFEST).unlink()
    for folder in sorted(root.rglob("*"),reverse=True):
        if folder.is_dir() and folder.relative_to(root).parts[0] in ("venv", "bin") and not any(folder.iterdir()):
            folder.rmdir()
    if not any(root.iterdir()):
        root.rmdir()
    print("Vault Relay удалён. Настройки и данные сохранены.")


def install(root):
    stage = root.with_name(root.name + ".new")
    previous = root.with_name(root.name + ".previous")
    updating = root.exists()
    if previous.exists():
        raise ValueError(f"Проверьте {previous}")
    if updating:
        owned = managed(root)
        if previous.exists() or any(p.is_file() and p not in owned and p != root/MANIFEST
                                    for p in root.rglob("*")):
            raise ValueError(f"Сохраните изменённые или добавленные файлы вне {root} перед обновлением")
    stage.mkdir(parents=True)
    try:
        venv.EnvBuilder(with_pip=False, symlinks=False).create(stage/"venv")
        package = stage/"venv"/"Lib"/"site-packages"/"vault_relay"
        package.mkdir(parents=True, exist_ok=True)
        for file in (SOURCE/"vault_relay").glob("*.py"):
            shutil.copyfile(file, package/file.name)
        for name in ("install.py", "install.cmd", "README.md", "LICENSE", "NOTICE.txt"):
            shutil.copyfile(SOURCE/name, stage/name)
        (stage/"bin").mkdir()
        (stage/SHIM).write_text(
            '@echo off\nsetlocal DisableDelayedExpansion\n'
            '"%~dp0..\\venv\\Scripts\\python.exe" -I -B -X utf8 -m vault_relay %*\n'
            'if "%errorlevel%"=="73" "%~dp0..\\install.cmd" finish-remove\n'
            'exit /b %errorlevel%\n',encoding="ascii")
        import subprocess
        subprocess.run([stage/"venv"/"Scripts"/"python.exe","-I","-B","-m","vault_relay","--version"],check=True)
        hashes = {p.relative_to(stage).as_posix():digest(p) for p in stage.rglob("*") if p.is_file()}
        (stage/MANIFEST).write_text(json.dumps(hashes),encoding="utf8")
        if updating:
            root.rename(previous)
        try:
            stage.rename(root)
            edit_path(root/"bin", True)
        except Exception:
            if not stage.exists():
                root.rename(stage)
            if updating and previous.exists():
                previous.rename(root)
            raise
        if updating:
            for p in owned:
                (previous/p.relative_to(root)).unlink()
            (previous/MANIFEST).unlink()
            for p in sorted(previous.rglob("*"),reverse=True):
                if p.is_dir() and not any(p.iterdir()):
                    p.rmdir()
            if not any(previous.iterdir()):
                previous.rmdir()
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    print("Готово. Откройте новый терминал и введите vault-relay")


if __name__ == "__main__":
    root = Path(os.environ["LOCALAPPDATA"])/"vault-relay"
    if sys.argv[1:] == ["finish-remove"] and SOURCE == root:
        uninstall(root)
    elif not sys.argv[1:] and SOURCE != root:
        install(root)
    else:
        sys.exit("Запустите vault-relay для удаления или install.cmd из нового архива для обновления.")
