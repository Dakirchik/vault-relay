"""Read-only discovery and verification of this product's v2 copies."""
import json
import os
from pathlib import Path
import re
from . import relay


def drives():
    home = Path.home()
    yield home / "Yandex.Disk"
    yield home / "Яндекс.Диск"
    yield home / "OneDrive"
    if os.getenv("OneDrive"):
        yield Path(os.environ["OneDrive"])
    if os.name == "nt":
        import ctypes
        api = ctypes.windll.kernel32
        mask = api.GetLogicalDrives()
        for i in range(26):
            path = chr(i+65) + ":\\"
            if mask & (1 << i) and api.GetDriveTypeW(path) in (2, 3):
                yield Path(path)
    else:
        for folder in (Path("/Volumes"), Path("/media") / home.name, Path("/run/media") / home.name):
            try:
                yield from folder.iterdir()
            except OSError:
                continue


def candidates(roots):
    # Bounded search, including one folder below a drive (e.g. USB/Backup).
    for path in dict.fromkeys(map(Path, roots)):
        yield path
        if path.name=="DAKIR-Relay" or not path.is_dir():
            continue
        try:
            for child in path.iterdir():
                if child.name.startswith((".", "$")) or child.name=="DAKIR-Relay":
                    continue
                try:
                    if relay.checked(path,child.name+"/DAKIR-Relay").is_dir():
                        yield child
                except (OSError,ValueError):
                    continue
        except OSError:
            continue


def discover(roots, manual=False):
    found = []
    for path in candidates(roots):
        try:
            path = path.expanduser().resolve()
            if path.name == "DAKIR-Relay":
                path = path.parent
            root = relay.checked(path, "DAKIR-Relay/v2/obsidian")
            if not root.is_dir():
                continue
            for folder in sorted(root.iterdir()):
                if not re.fullmatch("[a-zA-Z0-9_-]{1,48}", folder.name):
                    continue
                folder = relay.checked(root, folder.name)
                if (relay.checked(folder, "files").is_dir()
                        and relay.checked(folder, "index.json").is_file() and folder not in found):
                    found.append(folder)
        except (ValueError, OSError, RuntimeError):
            if manual:
                raise
    return found


def clean(text):
    return "".join(c for c in str(text) if c.isprintable())


class Copy:
    def __init__(self, path):
        self.path = path
        self.index = relay.load_index(relay.checked(path, "index.json"))
        if len({k.casefold() for k in self.index}) != len(self.index):
            raise ValueError("Duplicate paths / Повторяющиеся пути")

    def read(self, name):
        data = relay.checked(self.path, "files/" + name).read_bytes()
        if relay.digest(data) != self.index[name][0]:
            raise ValueError("Incomplete or changed copy / Дождитесь загрузки копии · " + clean(name))
        return data

    def separate(self, dest):
        root = self.path.parents[2]
        dest = dest.resolve()
        if dest.is_relative_to(root) or root.is_relative_to(dest):
            raise ValueError("Choose a separate destination / Выберите отдельную папку назначения")


import uuid


_unset = object()


def checksum(path):
    if path.exists():
        return relay.digest(path.read_bytes())
    return None


class Plan:
    def __init__(self, source, root, state):
        source.separate(root)
        self.source = source
        self.root = root
        self.backup = state / "restore" / "obsidian" / uuid.uuid4().hex
        source.separate(self.backup)
        self.pending = {}
        self.same = 0

    def add(self, name, data=None, expected=_unset):
        target = relay.checked(self.root, name)
        previous = checksum(target)
        if expected is not _unset and previous != expected:
            raise ValueError("Файл изменился · " + name)
        digest = self.source.index[name][0] if data is None else relay.digest(data)
        if previous == digest:
            self.same += 1
        else:
            self.pending[name] = (previous, data)

    def verify(self, name):
        previous, data = self.pending[name]
        dest = relay.checked(self.root, name)
        if checksum(dest) != previous:
            raise ValueError("Changed, preview again / Файл изменился · " + clean(name))
        return dest, self.source.read(name) if data is None else data

    def apply(self):
        # Preflight the complete selection before changing the first target.
        for name in self.pending:
            self.verify(name)
        for name, (old, _) in self.pending.items():
            if old:
                content = relay.checked(self.root, name).read_bytes()
                if relay.digest(content) != old:
                    raise ValueError("Changed / Файл изменился · " + clean(name))
                relay.atomic(relay.checked(self.backup, name), content)
        for name in self.pending:
            dest, data = self.verify(name)
            relay.atomic(dest, data)


def groups(copy):
    from .__main__ import allowed
    result = {}
    for name in sorted(copy.index):
        if not allowed(name, "all", {"remotely-save"}):
            continue
        if name.startswith(".obsidian/plugins/"):
            label = "Плагин · " + name.split("/")[2]
        elif name == ".obsidian/community-plugins.json":
            continue
        elif name.startswith(".obsidian/"):
            label = "Оформление и общие настройки"
        else:
            label = "Заметки и вложения"
        result.setdefault(label, []).append(name)
    return result


def plugin_list(content):
    result = json.loads(content)
    if not isinstance(result, list) or not all(isinstance(s, str) for s in result):
        raise ValueError("Проверьте community-plugins.json")
    return result


def prepare(copy, vault, state, selected):
    plan = Plan(copy, vault, state)
    options = groups(copy)
    plugins = set()
    for key in selected:
        names = options[key]
        if key.startswith("Плагин · "):
            plugin = names[0].split("/")[2]
            base = ".obsidian/plugins/" + plugin + "/"
            if base+"main.js" not in names or base+"manifest.json" not in names:
                raise ValueError("Неполный плагин · " + plugin)
            manifest = json.loads(copy.read(base+"manifest.json"))
            if not isinstance(manifest, dict) or manifest.get("id") != plugin:
                raise ValueError("Проверьте manifest.json · " + plugin)
            plugins.add(plugin)
        for name in names:
            plan.add(name)
    enabled = ".obsidian/community-plugins.json"
    plan.activate = []
    if plugins and enabled in copy.index:
        path = relay.checked(vault, enabled)
        old = path.read_bytes() if path.exists() else None
        current = plugin_list(old) if old is not None else []
        plan.activate = sorted(plugins.intersection(plugin_list(copy.read(enabled))) - set(current))
        if plan.activate:
            data = json.dumps(current + plan.activate, ensure_ascii=False, indent=2).encode()
            plan.add(enabled, data, relay.digest(old) if old is not None else None)
    return plan
