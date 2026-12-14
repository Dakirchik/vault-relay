"""Vault Relay menu."""
import json
import sys
import os
import shutil
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path.home()
CONFIG = HOME/".dakir-relay"/"vault-relay.json"


THEME = os.environ.get("DAKIR_THEME", "dark")
TOKENS = json.loads((HERE/"nova"/"tokens"/"nova.json").read_bytes())


def rgb(token):
    value = TOKENS[THEME][token]
    if value.startswith("$"):
        value = TOKENS["brand"][value[1:]]
    return ";".join(str(n) for n in bytes.fromhex(value[1:]))


def show(label, fg="ink", bg="bg"):
    width = max(16, min(76,shutil.get_terminal_size().columns-1))
    color = sys.stdout.isatty() and "NO_COLOR" not in os.environ and THEME in {"dark","light"}
    for line in textwrap.wrap(str(label), width-4) or [""]:
        text = f"  {line}".ljust(width)
        if color:
            text = f"\033[38;2;{rgb(fg)};48;2;{rgb(bg)}m{text}\033[0m"
        print(text.rstrip())


def title(label):
    if sys.stdout.isatty():
        print("\033[2J\033[H",end="")
    show("Vault Relay   /   Built by DAKIR", "ink", "raised")
    show(label, "onAction", "action")
    print()


MODES = {"plugins":"Плагины и их настройки", "notes":"Заметки и вложения", "all":"Заметки, плагины и оформление"}


def discover():
    registry = Path(os.environ.get("APPDATA",HOME/"AppData/Roaming"))/"obsidian/obsidian.json"
    try:
        paths = [Path(row["path"]) for row in json.loads(registry.read_bytes())["vaults"].values()]
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        paths = []
    paths.append(HOME/"Documents"/"Obsidian Vault")
    return list(dict.fromkeys(str(p) for p in paths if (p/".obsidian").is_dir()))


def load():
    data = json.loads(CONFIG.read_bytes()) if CONFIG.exists() else {}
    paths = discover()
    data.setdefault("vault",paths[0] if len(paths)==1 else "")
    data.setdefault("root","")
    data.setdefault("extra",[])
    data.setdefault("channel","main")
    data.setdefault("mode","plugins")
    data.setdefault("kind","1")
    return data


def save(data):
    from vault_relay.relay import atomic
    atomic(CONFIG,json.dumps(data,ensure_ascii=False,indent=2).encode())


def pause():
    input("\n  Enter — вернуться в меню ")


def choose(label, choices):
    show(label,"accent")
    for i,entry in enumerate(choices,1):
        show(f"{i}. {entry}")
    show("0. Назад","muted")
    key = input("  Выбор  ").strip()
    if key.isdecimal() and 1<=int(key)<=len(choices):
        return int(key)-1
    return None


def folder():
    path=input("  Путь к папке или Enter для выбора в Проводнике  ").strip().strip('"')
    if not path:
        try:
            import tkinter as tk
            from tkinter import filedialog
            try:
                window=tk.Tk()
            except tk.TclError:
                print("Введите путь вручную.")
                return ""
            window.withdraw()
            try:
                path=filedialog.askdirectory(parent=window,mustexist=True)
            finally:
                window.destroy()
        except (ImportError,RuntimeError):
            print("Введите путь вручную.")
    if not path:
        return ""
    p=Path(path).expanduser()
    if not p.is_dir():
        raise ValueError(f"Папка не найдена. Проверьте путь {p}")
    return str(p.resolve())


def roots(data):
    return [p for p in [data["root"],*data["extra"]] if p]


def summary(data):
    show("Компьютер    "+os.environ.get("COMPUTERNAME","Этот ПК"),"muted")
    show("Obsidian     "+(data["vault"] or "Выберите папку в пункте 3"))
    show("Что копируем    "+MODES[data["mode"]])
    if data["channel"]!="main":
        show("Набор    "+data["channel"])
    for i,p in enumerate(roots(data)):
        active=Path(p).is_dir()
        label="Git" if i==0 and data["kind"]=="2" else "Папка"
        show(f"{label}    {p}   ·   "+("подключена" if active else "недоступна"),"success" if active else "danger")
    if not roots(data):
        show("Новый ПК? Нажмите R для поиска копий. Для обмена добавьте диск в пункте 3.","accent")
    print()


def settings(data):
    while True:
        title("Настройки")
        summary(data)
        key=choose("Что изменить?",["Папка Obsidian","Что синхронизировать","Добавить диск или папку",
                                  "Отключить папку без удаления файлов","Выбрать приватный Git-репозиторий",
                                  "Имя набора для второго хранилища Obsidian"])
        if key is None:
            return
        if key==0:
            found=discover()
            ix=choose("Где ваши заметки?",found+["Другая папка"])
            if ix is None:
                continue
            path=found[ix] if ix<len(found) else folder()
            if path:
                data["vault"]=path
        if key==1:
            ix=choose("Что переносить?",list(MODES.values()))
            if ix is not None:
                data["mode"]=list(MODES)[ix]
        if key in (2,4):
            if key==4 and data["kind"]=="2":
                show("Сначала отключите прежний Git-репозиторий.","danger")
                pause()
                continue
            disk=HOME/"Yandex.Disk"
            if key==2 and disk.is_dir():
                ix=choose("Куда сохранять?",["Яндекс Диск","Внешний диск или другая папка"])
                if ix is None:
                    continue
                path=str(disk) if ix==0 else folder()
            else:
                path=folder()
            if not path:
                continue
            if key==4 and not (Path(path)/".git").exists():
                raise ValueError("Выберите отдельную папку с локальной копией приватного репозитория.")
            paths=roots(data)
            if path in paths:
                continue
            if key==4:
                paths.insert(0,path)
                data["kind"]="2"
            else:
                paths.append(path)
            data["root"],data["extra"]=paths[0],paths[1:]
        if key==3:
            paths=roots(data)
            ix=choose("Отключить только от синхронизации",paths)
            if ix is None:
                continue
            paths.pop(ix)
            if ix==0:
                data["kind"]="1"
            data["root"],data["extra"]=(paths or [""])[0],paths[1:]
        if key==5:
            import re
            channel=input("  Новое имя (латиница, цифры, дефис) или Enter для отмены  ").strip()
            if channel:
                if not re.fullmatch("[a-zA-Z0-9_-]{1,48}",channel):
                    raise ValueError("Используйте до 48 букв или цифр без пробелов.")
                data["channel"]=channel
        save(data)


def sync(data, apply=False, repeat=False):
    from vault_relay.__main__ import main
    if not data["vault"] or not roots(data):
        show("Выберите папку Obsidian и хотя бы один диск в настройках.","accent")
        settings(data)
        if not data["vault"] or not roots(data):
            return
    if not Path(data["vault"]).is_dir():
        raise ValueError("Папка Obsidian недоступна. Выберите другую в настройках.")
    args=[data["vault"],"--state",str(CONFIG.parent),"--mode",data["mode"],"--git" if data["kind"]=="2" else "--store",
          data["root"],"--channel",data["channel"]]
    for path in data["extra"]:
        args+=["--mirror",path]
    title("Пробный запуск • файлы не меняются")
    summary(data)
    if data["kind"]=="2":
        show("Проверяется локальный клон. При обмене Git также скачает новые изменения.","accent")
    code=main(args)
    if code not in (0,1) or not apply:
        pause()
        return
    show("Файлы будут доступны всем, у кого есть доступ к выбранным папкам.","accent")
    if repeat:
        show("Повторять каждые 5 минут до Ctrl+C.","accent")
    if input("  1. Начать обмен    Enter. Отмена  ").strip()!="1":
        return
    code=main(args+["--apply"]+(["--watch","300"] if repeat else []))
    show({0:"Синхронизация завершена.",1:"Есть конфликты. Сравните сохранённые копии.",
          130:"Автоматический обмен остановлен."}.get(code,"Обмен прерван. Проверьте сообщение выше."),
         "success" if code==0 else "accent")
    pause()



def restore_here(data):
    from vault_relay import restore as r
    title("1 из 4 · Откуда восстановить")
    sources = r.discover([*roots(data), *r.drives()])
    show("Копия на диске не изменится. Выберите доверенный источник.", "muted")
    i = choose("Найдено копий · "+str(len(sources)),
               [r.clean(p) for p in sources]+["Указать папку с DAKIR-Relay вручную"])
    if i is None:
        return
    if i == len(sources):
        path = folder()
        if not path:
            return
        sources = r.discover([path], manual=True)
        if not sources:
            raise ValueError("Здесь нет копии Obsidian. Проверьте папку и загрузку файлов.")
        i = 0 if len(sources)==1 else choose("Выберите набор", [str(p) for p in sources])
        if i is None:
            return
    copy = r.Copy(sources[i])
    groups = r.groups(copy)
    if not groups:
        raise ValueError("В этой копии нет файлов для восстановления.")
    title("2 из 4 · Куда записать")
    vaults = list(dict.fromkeys(p for p in [data["vault"], *discover()] if p and Path(p).is_dir()))
    i = choose("Хранилище Obsidian на этом ПК", vaults+["Выбрать другую папку"])
    if i is None:
        return
    path = vaults[i] if i<len(vaults) else folder()
    if not path:
        return
    vault = Path(path).resolve()
    if vault.name.lower()==".obsidian":
        vault = vault.parent
    if not (vault/".obsidian").is_dir() and any(vault.iterdir()):
        raise ValueError("Выберите хранилище с .obsidian или пустую папку для нового хранилища.")
    title("3 из 4 · Что восстановить")
    show("Плагин включает настройки. Remotely Save пропускается.", "muted")
    show("Если заметки уже переносит Remotely Save, выберите только плагины.", "muted")
    names = sorted(groups, key=lambda x: (not x.startswith("Плагин"), x))
    for j,key in enumerate(names, 1):
        show(f"{j}. {r.clean(key)} · файлов {len(groups[key])}")
    show("А — всё    П — все плагины    0 — назад", "accent")
    answer = input("  Введите номера через запятую или букву  ").strip().lower()
    if answer in ("", "0"):
        return
    if answer in ("а","a"):
        selected = names
    elif answer in ("п","p"):
        selected = [k for k in names if k.startswith("Плагин")]
    else:
        nums = answer.replace(",", " ").split()
        if not nums or not all(x.isdecimal() and 1<=int(x)<=len(names) for x in nums):
            raise ValueError("Проверьте номера. Ничего не записано.")
        selected = list(dict.fromkeys(names[int(x)-1] for x in nums))
    if not selected:
        raise ValueError("Плагины в копии не найдены.")
    plan = r.prepare(copy, vault, CONFIG.parent, selected)
    title("4 из 4 · Проверка перед восстановлением")
    show("С диска · "+r.clean(copy.path))
    show("На ПК · "+str(vault))
    show("Выбрано · "+r.clean(", ".join(selected)))
    if plan.activate:
        show("Включить · "+r.clean(", ".join(plan.activate)), "accent")
    count = sum(bool(old) for old,_ in plan.pending.values())
    show(f"Добавить {len(plan.pending)-count} · заменить {count} · без изменений {plan.same}")
    if not plan.pending:
        pause()
        return
    if count:
        show("Резервная копия · "+str(plan.backup))
    show("Закройте Obsidian. Плагины могут выполнять код.", "danger")
    choice = input("  1. Восстановить    2. Список файлов    Enter. Отмена  ").strip()
    if choice=="2":
        for name,(old,_) in plan.pending.items():
            show(("Заменить · " if old else "Добавить · ")+r.clean(name))
        choice = input("  1. Восстановить    Enter. Отмена  ").strip()
    if choice=="1":
        plan.apply()
        show(f"Готово · записано файлов {len(plan.pending)}. Откройте Obsidian.", "accent")
        pause()




def dashboard(data):
    title("Синхронизация Obsidian")
    summary(data)
    for line in ["R. Восстановить на этом ПК","1. Синхронизировать","2. Пробный запуск без записи","3. Настройки",
                 "4. Открыть папку с копией","5. Как пользоваться и удалить программу",
                 "6. Сменить тему","7. Повторять каждые 5 минут","8. О DAKIR","9. Проверить обновления (нужен интернет)",
                 "U. Удалить Vault Relay…","0. Выход"]:
        show(line,"accent")


def start():
    global THEME
    if os.name=="nt" and sys.stdout.isatty():
        os.system("")
    data=load()
    while True:
        try:
            dashboard(data)
            cmd=input("\n  Выбор  ").strip()
            if cmd=="0":
                return
            if cmd.lower() in ("r","к"):
                restore_here(data)
            elif cmd in ("1","2","7"):
                sync(data,cmd!="2",cmd=="7")
            elif cmd=="3":
                settings(data)
            elif cmd=="4":
                paths=roots(data)
                ix=choose("Какую папку открыть?",paths)
                if ix is not None:
                    path=Path(paths[ix])/"DAKIR-Relay/v2/obsidian"/data["channel"]/"files"
                    if path.is_dir() and os.name=="nt":
                        os.startfile(path)
                    else:
                        show(str(path) if path.is_dir() else "Копия пока не создана или диск отключён.")
                        pause()
            elif cmd=="5":
                title("Справка")
                show("В пункте 3 выберите папку Obsidian и добавьте диски. В пункте 2 проверьте список. Пункт 1 запускает обмен после подтверждения.")
                show("На втором ПК укажите его папку Obsidian и тот же диск с копией.")
                show("Чтобы отключить диск, выберите «Настройки → Отключить папку». Копии сохранятся.")
                show("Для удаления выберите U в главном меню и подтвердите действие. Заметки и копии останутся на месте.")
                show("Подробности в файле README.md рядом со Start.cmd.")
                pause()
            elif cmd=="6":
                THEME="light" if THEME=="dark" else "dark"
            elif cmd=="9":
                from vault_relay.maintenance import latest,open_page,LATEST
                try:
                    version,new=latest()
                    if new:
                        show("Доступна версия "+version)
                        if input("  1. Открыть загрузку    Enter. Назад  ").strip()=="1" and not open_page():
                            show(LATEST)
                    else:
                        show("Новых версий нет.")
                except (OSError,ValueError,TypeError,KeyError):
                    show("Проверьте интернет или откройте "+LATEST)
                pause()
            elif cmd.lower() in ("u","г"):
                from vault_relay.maintenance import remove_portable
                show("Удалить Vault Relay из "+str(HERE)+"?")
                show("Заметки, настройки, копии и изменённые файлы сохранятся.")
                if input("  1. Удалить    Enter. Отмена  ").strip()=="1":
                    show("Удалено файлов программы — "+str(remove_portable(HERE)))
                    return
            elif cmd=="8":
                show("DAKIR — Инженерия повседневности.")
                import webbrowser
                show("Алексей Фомин")
                show("1. Сайт      https://dakir.tech/")
                show("2. Telegram  https://t.me/dakirtech")
                link=input("  Выберите ссылку или нажмите Enter для возврата  ").strip()
                if link in ("1","2"):
                    webbrowser.open("https://dakir.tech/" if link=="1" else "https://t.me/dakirtech")
        except (ValueError,OSError) as exc:
            show(str(exc),"danger")
            pause()


if __name__=="__main__":
    try:
        start()
    except (KeyboardInterrupt,EOFError):
        pass
    except (ValueError,OSError) as exc:
        print("Проверьте настройки",CONFIG,exc)
        sys.exit(1)
