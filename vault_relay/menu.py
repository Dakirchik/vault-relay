"""Vault Relay · interactive Windows menu."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
import re
import sys
import webbrowser

from . import maintenance, restore, relay, __version__
from .tui import Item, Term, select, ask_text, view, Quit, DIM, GREEN, YELLOW, RED

HERE = Path(__file__).resolve().parents[1]
HOME = Path.home()
CONFIG = HOME/".dakir-relay"/"vault-relay.json"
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




def roots(data):
    return [p for p in [data["root"], *data["extra"]] if p]


def summary(data):
    return [("Obsidian · "+(data["vault"] or "Папка не выбрана"),DIM),
            (MODES[data["mode"]]+" · "+data["channel"],DIM)] + [
        (path,GREEN) if Path(path).is_dir() else ("Недоступна · "+path,RED)
        for path in roots(data)]


def menu(t,title,options,extra=(),start=None,crumbs="Главная"):
    notes = {}
    items = []
    for key,label,description in options:
        items.append(Item(key,label,header=key.startswith("#")))
        notes[key]=description
    def details(it):
        return [(it.label,GREEN),("", ""),(notes[it.key],""),("", ""),*extra]
    result = select(t,items,title=title,crumbs=crumbs,details=details,start=start)
    return None if result.back or not result.keys else result.keys[0]


def confirm(t,title,label,lines):
    return menu(t,title,[("no","Отмена","Вернуться без изменений."),
                         ("yes",label,"Подтвердите действие после проверки.")],
                lines,crumbs="Подтверждение")=="yes"


def browse_folder(initial=None):
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        return None

    try:
        window = tk.Tk()
        try:
            window.withdraw()
            return filedialog.askdirectory(parent=window, initialdir=str(initial or HOME), mustexist=True)
        finally:
            window.destroy()
    except tk.TclError:
        return None


def folder(t, initial=None):
    last = None
    while True:
        last = menu(t, "Где находится папка?", [
            ("dialog", "Открыть проводник", "Выберите папку на этом компьютере или на диске."),
            ("manual", "Ввести путь", "Вставьте полный путь к папке.")],
            start=last, crumbs="Выбор папки")
        if last is None:
            return None
        if last == "dialog":
            path = browse_folder(initial)
            if path is None:
                view(t, [("Окно выбора недоступно. Введите путь вручную.", YELLOW)], title="Выбор папки")
                continue
        else:
            path = ask_text(t, "Полный путь", title="Выбор папки", back_on_empty=True)
        if not path:
            continue
        candidate = Path(path.strip().strip('"')).expanduser()
        if candidate.is_dir():
            return str(candidate.resolve())
        view(t, [("Папка не найдена · " + str(candidate), RED)], title="Выбор папки")


def vault_path(t, data, restoring=False, previous=None):
    configured = data["vault"]
    paths = list(dict.fromkeys(str(Path(p).resolve()) for p in (configured, *discover()) if p and Path(p).is_dir()))
    if previous is not None and str(previous) not in paths:
        paths.append(str(previous))
    start = str(previous) if previous is not None else None
    while True:
        options = [(p, Path(p).name or p, p) for p in paths]
        if configured and paths and paths[0] == str(Path(configured).resolve()):
            p, label, _ = options[0]
            options[0] = (p, label + " · текущее хранилище", p)
        key = menu(t, "Куда записывать файлы Obsidian?", options + [
            ("other", "Другая папка", "Выберите хранилище или пустую папку для нового.")],
            start=start, crumbs="2/4 · Восстановление" if restoring else "Настройки › Папка Obsidian")
        if key is None:
            return None
        start = key
        path = folder(t, previous or (paths[0] if paths else None)) if key == "other" else key
        if not path:
            continue
        vault = Path(path).resolve()
        if vault.name.lower() == ".obsidian":
            vault = vault.parent
        if not (vault / ".obsidian").is_dir() and any(vault.iterdir()) and (restoring or data["mode"] != "notes"):
            view(t, [("Выберите хранилище с .obsidian или пустую папку.", RED)], title="Папка Obsidian")
            continue
        return vault


SETTINGS = [
    ("#local","На этом ПК",""),
    ("vault","Папка Obsidian","Выберите местное хранилище. Здесь программа читает и обновляет файлы."),
    ("mode","Что переносить","Выберите только плагины, только заметки или оба набора с оформлением."),
    ("#storage","Копии на дисках",""),
    ("add","Добавить диск или папку","Подключите Яндекс Диск, другой облачный каталог или внешний диск. Можно добавить несколько."),
    ("git","Подключить приватный Git","Укажите отдельный локальный клон. При обмене Git получает и отправляет изменения."),
    ("disconnect","Отключить папку","Исключите папку из обмена. Копии останутся на диске."),
    ("channel","Имя набора","Используйте разные имена для разных хранилищ Obsidian. На обоих ПК укажите одинаковое имя."),
]


def settings(t,data):
    key=None
    while True:
        key=menu(t,"Настройки",SETTINGS,summary(data),key,"Главная › Настройки")
        if not key:
            return
        paths=roots(data)
        if key=="vault":
            vault=vault_path(t,data)
            if not vault:
                continue
            data["vault"]=str(vault)
        elif key=="mode":
            mode=menu(t,"Состав обмена",[
                ("plugins",MODES["plugins"],"Если заметки переносит Remotely Save, выберите этот режим. Его папка исключена."),
                ("notes",MODES["notes"],"Файлы и вложения за пределами скрытых папок. Плагины останутся локальными."),
                ("all",MODES["all"],"Также темы, сниппеты и общие настройки. Раскладка окон остаётся на ПК.")],
                start=data["mode"],crumbs="Настройки › Состав")
            if not mode:
                continue
            data["mode"]=mode
        elif key in ("add","git"):
            if key=="git" and data["kind"]=="2":
                raise ValueError("Сначала отключите прежний Git-репозиторий.")
            yandex=HOME/"Yandex.Disk"
            kind="other"
            if key=="add" and yandex.is_dir():
                kind=menu(t,"Куда сохранять копии?",[
                    ("yandex","Яндекс Диск",str(yandex)),
                    ("other","Другая папка или диск","Выберите папку или введите её путь.")],crumbs="Настройки › Диски")
            if not kind:
                continue
            path=str(yandex) if kind=="yandex" else folder(t)
            if not path or path in paths:
                continue
            if key=="git":
                if not (Path(path)/".git").exists():
                    raise ValueError("Выберите отдельный клон Git.")
                data["kind"]="2"
                paths.insert(0,path)
            else:
                paths.append(path)
        elif key=="disconnect":
            if not paths:
                view(t,[("Сначала добавьте папку.",DIM)],title="Нет подключённых папок")
                continue
            path=menu(t,"Какую папку отключить?",[(p,p,"Остановить обмен с этой папкой.") for p in paths],
                      crumbs="Настройки › Диски")
            if not path or not confirm(t,"Отключить папку?","Отключить",[(path,GREEN),("Копии останутся на диске.",DIM)]):
                continue
            if paths.index(path)==0:
                data["kind"]="1"
            paths.remove(path)
        else:
            name=ask_text(t,"Латиница, цифры, дефис или подчёркивание",title="Имя набора",default=data["channel"])
            if not name:
                continue
            if not re.fullmatch("[a-zA-Z0-9_-]{1,48}",name):
                raise ValueError("Укажите имя длиной от 1 до 48 знаков.")
            data["channel"]=name
        data["root"],data["extra"]=(paths or [""])[0],paths[1:]
        save(data)


def sync(t,data,key):
    from .__main__ import main
    if not data["vault"] or not roots(data):
        settings(t,data)
        if not data["vault"] or not roots(data):
            return
    if not Path(data["vault"]).is_dir():
        raise ValueError("Выберите доступную папку Obsidian в настройках.")
    args=[data["vault"],"--state",str(CONFIG.parent),"--mode",data["mode"],
          "--git" if data["kind"]=="2" else "--store",data["root"],"--channel",data["channel"]]
    for path in data["extra"]:
        args+=["--mirror",path]

    def run(apply):
        buf=io.StringIO()
        with redirect_stdout(buf),redirect_stderr(buf):
            code=main(args+(["--apply"] if apply else []))
        view(t,[(restore.clean(line),"") for line in buf.getvalue().splitlines()],
             title=("Ошибка" if code not in (0,1) else "Пробный запуск · без записи" if not apply else
                    "Есть конфликты" if code else "Синхронизация завершена"))
        return code

    if run(False) not in (0,1) or key=="preview":
        return
    repeat=key=="watch"
    notes=[("Закройте Obsidian. Копии доступны без пароля.",YELLOW),*summary(data)]
    if repeat:
        notes.insert(0,("Каждые 5 минут до Ctrl+C.",YELLOW))
    if data["kind"]=="2":
        notes.append(("Git получит изменения перед записью.",YELLOW))
    if confirm(t,"Обмен в обе стороны","Начать обмен" if not repeat else "Запустить каждые 5 минут",notes):
        if repeat:
            with t.suspend():
                print("Остановить обмен · Ctrl+C")
                main(args+["--apply","--watch","300"])
        else:
            run(True)


def restore_source(t, data, previous):
    sources = restore.discover([*roots(data), *restore.drives()])
    if previous is not None and previous.path not in sources:
        sources.append(previous.path)
    last = str(sources.index(previous.path)) if previous is not None else None
    while True:
        key=menu(t,"1/4 · Откуда восстановить",
                 [(str(i),p.name+" · "+str(p.parents[3]),str(p)) for i,p in enumerate(sources)]+[
                 ("manual","Указать другую папку","Укажите папку с DAKIR-Relay.")],
                 [("Источник не изменится. Используйте доверенную копию.",YELLOW)],start=last, crumbs="Восстановление")
        if not key:
            return
        if key!="manual":
            return restore.Copy(sources[int(key)])
        path=folder(t)
        last = "manual"
        if not path:
            continue
        found = restore.discover([path], manual=True)
        if not found:
            view(t, [("Нет копии Obsidian. Проверьте путь и загрузку файлов.", RED)],
                 title="Откуда восстановить")
            continue
        sources = list(dict.fromkeys([*sources, *found]))
        last = str(sources.index(found[0]))


def restore_here(t, data):
    copy = vault = None
    step = "source"
    while True:
        if step == "source":
            previous = copy
            copy = restore_source(t, data, previous)
            if copy is None:
                return
            groups=restore.groups(copy)
            if not groups:
                raise ValueError("В этой копии нет файлов для восстановления.")
            plugins=[k for k in groups if k.startswith("Плагин")]
            others=[k for k in groups if k not in plugins]
            items=[]
            for label,keys in [("Плагины и их настройки",plugins),("Содержимое хранилища",others)]:
                if keys:
                    items.append(Item("#"+label,label,header=True))
                    items.extend(Item(k,k.removeprefix("Плагин · "),str(len(groups[k])),DIM) for k in keys)
            def details(it):
                return [(it.label,GREEN),("→ "+str(vault),DIM),
                        ("Remotely Save пропускается. Если он переносит заметки, оставьте их без отметки.",YELLOW),
                        *[(restore.clean(p),"") for p in groups[it.key]]]

            if previous is None or copy.path != previous.path:
                chosen = plugins
            step = "destination"
        if step == "destination":
            picked = vault_path(t, data, True, previous=vault)
            if picked is None:
                step = "source"
                continue
            vault = picked
            step = "items"
        result = select(t, items, title="3/4 · Что восстановить", crumbs="Восстановление",
                        details=details, multi=True, selected=chosen, empty_means_cursor=False)
        if result.back:
            chosen = result.marked
            step = "destination"
            continue
        chosen = result.keys
        plan=restore.prepare(copy,vault,CONFIG.parent,chosen)
        count=sum(bool(old) for old,_ in plan.pending.values())
        lines=[("Из · "+str(copy.path),DIM),("На ПК · "+str(vault),GREEN),
               (f"Добавить {len(plan.pending)-count} · заменить {count} · без изменений {plan.same}","")]
        if not plan.pending:
            view(t,lines,title="Выбранные файлы уже совпадают")
            return
        lines.append(("Закройте Obsidian. Плагины могут выполнять код.",YELLOW))
        if count:
            lines.append(("Резервная копия · "+str(plan.backup),DIM))
        if plan.activate:
            lines.append(("Включить · "+", ".join(plan.activate),YELLOW))
        while True:
            key=menu(t,"4/4 · Проверка",[
                ("back","Изменить выбор","Вернуться к списку без записи."),
                ("files","Посмотреть файлы","Показать добавления и замены."),
                ("yes","Восстановить","Записать выбранные файлы на этот ПК.")],lines,crumbs="Восстановление")
            if key!="files":
                break
            view(t,lines+[(("Заменить · " if old else "Добавить · ")+restore.clean(name),"")
                          for name,(old,_) in plan.pending.items()],title="План восстановления")
        if key in (None, "back"):
            continue
        if key=="yes":
            plan.apply()
            view(t,[(f"Записано файлов · {len(plan.pending)}",GREEN),(str(vault),DIM)],title="Готово · откройте Obsidian")
        return


HOME_MENU = [
    ("#transfer","Перенос между ПК",""),
    ("exchange","Обменять изменения","Obsidian ↔ диски. Сначала покажем, что изменится. Запись только после подтверждения."),
    ("preview","Посмотреть изменения","Пробный запуск без записи. Проверьте список отправляемых и получаемых файлов."),
    ("restore","Восстановить с диска","Диск → этот ПК. Выберите плагины, настройки и заметки. На диск ничего не отправится."),
    ("watch","Повторять каждые 5 минут","Обмен в обе стороны после подтверждения. Для остановки нажмите Ctrl+C."),
    ("#folders","Хранилища",""),
    ("settings","Настройки","Выберите хранилище Obsidian, состав копии и диски. Недоступные папки можно отключить."),
    ("browse","Открыть папку с копией","Показать содержимое выбранной копии в проводнике."),
    ("#app","Программа",""),
    ("theme","Сменить тему","Переключить светлую и тёмную темы. Быстрая клавиша T."),
    ("update","Проверить обновления","Нужен интернет. Проверим последнюю версию на GitHub. Сейчас установлена "+__version__+"."),
    ("help","Как пользоваться","Краткая инструкция для первого обмена и восстановления."),
    ("dakir","О DAKIR","Открыть сайт или канал Telegram в браузере."),
    ("remove","Удалить Vault Relay","Только после подтверждения. Заметки, настройки, копии и изменённые файлы сохранятся."),
    ("quit","Выход","Закрыть программу. Настройки останутся на этом ПК."),
]


def start(t):
    data=load()
    key=None
    while True:
        key=menu(t,"Синхронизация Obsidian",HOME_MENU,summary(data),key)
        if key in (None,"quit"):
            return
        try:
            if key in ("exchange","preview","watch"):
                sync(t,data,key)
            elif key=="settings":
                settings(t,data)
            elif key=="restore":
                restore_here(t,data)
            elif key=="browse":
                paths=roots(data)
                if not paths:
                    raise ValueError("Добавьте диск в настройках.")
                path=menu(t,"Где открыть копию?",[(p,p,"Открыть в проводнике.") for p in paths])
                if path:
                    files=relay.checked(Path(path).resolve(),"DAKIR-Relay/v2/obsidian/"+data["channel"]+"/files")
                    if files.is_dir() and os.name=="nt":
                        os.startfile(files)
                    else:
                        view(t,[(str(files),DIM)],title="Путь к копии" if files.is_dir() else "Нет доступной копии")
            elif key=="theme":
                os.environ["DAKIR_THEME"]="dark" if os.environ.get("DAKIR_THEME")=="light" else "light"
            elif key=="help":
                view(t,[("Первый ПК",GREEN),("В настройках выберите папку Obsidian, что переносить и куда сохранить копии.",""),
                        ("Закройте Obsidian. Выберите «Обменять изменения», проверьте список и подтвердите.",""),
                        ("Новый ПК",GREEN),("Выберите «Восстановить с диска». Пробел меняет выбор, Enter показывает следующий шаг.",""),
                        ("Если заметки переносит Remotely Save, выберите только плагины.",YELLOW),
                        ("Инструкции по удалению есть в README.md.",DIM)],title="Как пользоваться")
            elif key=="update":
                try:
                    version,new=maintenance.latest()
                except (OSError,ValueError,TypeError,KeyError):
                    raise ValueError("Проверьте интернет или откройте "+maintenance.LATEST)
                if new:
                    if confirm(t,"Доступна версия "+version,"Открыть загрузку",[(maintenance.LATEST,DIM)]):
                        maintenance.open_page()
                else:
                    view(t,[(version,GREEN)],title="Новых версий нет")
            elif key=="remove":
                root = Path(sys.prefix).parent
                installed = (sys.prefix != sys.base_prefix and HERE == root/"venv"/"Lib"/"site-packages"
                             and (root/"vault-install.json").is_file())
                if confirm(t,"Удалить Vault Relay?","Удалить программу",[(str(root if installed else HERE),RED),
                           ("Заметки, настройки, копии и изменённые файлы сохранятся.","")]):
                    if installed:
                        raise SystemExit(73)  # shim removes the venv after Python exits
                    count=maintenance.remove_portable(HERE)
                    view(t,[(str(count),GREEN)],title="Удалено файлов программы")
                    return
            elif key=="dakir":
                link=menu(t,"DAKIR — Инженерия повседневности.",[
                    ("site","Сайт","https://dakir.tech/"),("tg","Telegram","https://t.me/dakirtech")])
                if link:
                    webbrowser.open("https://dakir.tech/" if link=="site" else "https://t.me/dakirtech")
        except (ValueError,OSError,RuntimeError) as exc:
            view(t,[(restore.clean(exc),RED)],title="Не удалось выполнить действие")


def main():
    try:
        with Term() as terminal:
            start(terminal)
    except (Quit,KeyboardInterrupt,EOFError):
        pass
    except (ValueError,OSError) as exc:
        print("Проверьте настройки",CONFIG,exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
