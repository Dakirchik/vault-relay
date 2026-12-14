import argparse
import sys
from pathlib import Path
from . import relay


def allowed(name, mode, exclude):
    parts = name.split("/")
    if parts[0] != ".obsidian":
        return mode != "plugins" and not any(p.startswith(".") for p in parts)
    if mode == "notes" or len(parts) < 2:
        return False
    if parts[1] == "plugins":
        return (len(parts) == 4 and parts[2].lower() not in exclude
                and parts[3] in {"main.js", "manifest.json", "styles.css", "data.json"})
    if parts[1] == "community-plugins.json":
        return len(parts) == 2
    return mode == "all" and (parts[1] in {"themes", "snippets", "icons"}
                              or (len(parts) == 2 and parts[1].endswith(".json")
                                  and not parts[1].startswith("workspace")))


def main(argv=None):
    # Redirected Windows output may use a legacy code page without Cyrillic.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    p = argparse.ArgumentParser(prog="vault-relay", description="DAKIR · Vault Relay")
    from . import __version__
    p.add_argument("--version", action="version", version="Vault Relay "+__version__)
    if not (sys.argv[1:] if argv is None else argv):
        from .menu import main as show_menu
        return show_menu()
    p.add_argument("vault", type=Path)
    p.add_argument("--mode", choices=["plugins", "notes", "all"], default="plugins")
    p.add_argument("--exclude-plugin", action="append", default=[])
    p.add_argument("--include-remotely-save", action="store_true")
    relay.options(p)
    a = p.parse_args(argv)
    if not a.vault.is_dir():
        p.error("Выберите существующую папку хранилища")
    exclude = {x.lower() for x in a.exclude_plugin}
    if not a.include_remotely_save:
        exclude.add("remotely-save")
    if a.mode != "notes":
        print("Закройте Obsidian перед заменой плагинов. Используйте только доверенное хранилище.")
    files = relay.Files(a.vault, lambda name: allowed(name, a.mode, exclude))
    return relay.run(a, lambda: relay.exchange(a, files, "obsidian"))


if __name__ == "__main__":
    raise SystemExit(main())
