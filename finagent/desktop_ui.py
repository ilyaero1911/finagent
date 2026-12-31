"""Private, local enrollment window. No browser, HTTP form or shell arguments."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from . import desktop as app
from . import stream
from .vault import SUFFIX, StorageError, valid


def configure(path, value, allowed):
    if not allowed or not valid(value):
        return "Нужны разрешение и refresh-токен БКС без пробелов."
    with app.lock("control").acquire(timeout=30):
        if not app.VAULT.configured():
            if path.suffix != SUFFIX or path.exists() or path.is_symlink():
                return "Выберите новое имя с расширением .finagent-key. Чужие файлы не перезаписываются."
            # Enrollment is local. Only the detached worker needs the network.
            app.VAULT.enroll(path, value)
            app.start()
            return (
                "Файл зашифрован и сохранён. Статус подключения к БКС показан вверху."
            )
        # A failed replacement must leave the existing credential and feed intact.
        if path != app.VAULT.details()[0]:
            raise StorageError()
        app.VAULT.load()
        try:
            _, refreshed, _ = stream.exchange(value)
        except PermissionError:
            return app.MESSAGES["denied"]
        except (requests.RequestException, ValueError, KeyError, TypeError):
            return "БКС недоступен. Старый токен сохранён. Повторите замену позже."
        app.stop("feed")
        app.VAULT.replace(refreshed)
        app.start()
        return "Токен проверен и зашифрован. Можете закрыть это окно."


def forget():
    with app.lock("control").acquire(timeout=30):
        app.stop("feed")
        if app.VAULT.forget():
            return "Файл и ключ удалены. Для отзыва токена у брокера используйте кабинет БКС."
        return "Ключ удалён. Недоступный или изменённый файл оставлен на месте."


def reconnect():
    with app.lock("control").acquire(timeout=30):
        app.stop("feed")
        app.start()
    return "Повторное подключение запущено."


def paste_token(entry, feedback):
    """Only invoked by an explicit paste gesture. Replace the entire token."""
    import tkinter as tk

    if entry.instate(["disabled"]):
        return "break"
    try:
        value = entry.clipboard_get().strip()
    except (tk.TclError, UnicodeError):
        value = ""
    if not value:
        feedback.set("Нет текста для вставки. Скопируйте токен и нажмите «Вставить».")
    elif not valid(value):
        feedback.set(
            "Текст не вставлен. Скопируйте только токен, без подписи и пробелов."
        )
    else:
        entry.delete(0, "end")
        entry.insert(0, value)
        entry.icursor("end")
        entry.xview_moveto(1)
        entry.focus_set()
        feedback.set("Токен вставлен. Содержимое скрыто.")
    return "break"


def token_field(box, feedback):
    import tkinter as tk
    from tkinter import ttk

    entry = ttk.Entry(box, show="•", width=38, exportselection=False)
    entry.grid(row=5, column=0, sticky="ew", ipady=4)

    def paste(event=None):
        return paste_token(entry, feedback)

    button = ttk.Button(box, text="Вставить", command=paste)
    button.grid(row=5, column=1, padx=(10, 0), sticky="ew")
    menu = tk.Menu(entry, tearoff=False)
    menu.add_command(label="Вставить токен", command=paste)

    def popup(event):
        if not entry.instate(["disabled"]):
            menu.tk_popup(event.x_root, event.y_root)
        return "break"

    entry.bind("<Button-3>", popup)
    entry.bind("<<Paste>>", paste)
    entry.bind("<Shift-Insert>", paste)
    modifiers = ["Control"]
    if box.tk.call("tk", "windowingsystem") == "aqua":
        modifiers.append("Command")
        entry.bind("<Control-Button-1>", popup)
        entry.bind("<Button-2>", popup)
    for modifier in modifiers:
        for key in ("v", "V", "Cyrillic_em", "Cyrillic_EM"):
            entry.bind(f"<{modifier}-{key}>", paste)
    return entry, button


def settings():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("FinAgent  ·  Локальное сохранение БКС")
    root.resizable(False, False)
    box = ttk.Frame(root, padding=24)
    box.grid(sticky="nsew")
    box.columnconfigure(0, weight=1)
    pool = ThreadPoolExecutor(max_workers=1)
    family = (
        "Helvetica"
        if root.tk.call("tk", "windowingsystem") == "aqua"
        else "TkDefaultFont"
    )
    agreement = tk.BooleanVar()
    location = tk.StringVar()
    status = tk.StringVar()
    notice = tk.StringVar()
    current = None
    busy = False

    def label(row, **kwargs):
        ttk.Label(box, wraplength=480, justify="left", **kwargs).grid(
            row=row, column=0, columnspan=2, sticky="w", pady=5
        )

    def choose():
        filename = filedialog.asksaveasfilename(
            parent=root,
            title="Новый зашифрованный файл",
            initialfile="BCS" + SUFFIX,
            defaultextension=SUFFIX,
            filetypes=[("FinAgent", "*" + SUFFIX)],
        )
        if filename:
            location.set(filename)
            path.xview_moveto(1)
            agreement.set(False)
            update()

    def update():
        nonlocal current
        configured = app.VAULT.configured()
        if configured != current:
            current = configured
            agreement.set(False)
            try:
                location.set(
                    str(
                        app.VAULT.details()[0]
                        if configured
                        else app.ROOT.resolve() / ("BCS" + SUFFIX)
                    )
                )
            except StorageError:
                location.set("Настройки повреждены")
            path.xview_moveto(1)
        for button in (remove, retry):
            button.configure(state="normal" if configured and not busy else "disabled")
        select.configure(state="disabled" if configured or busy else "normal")
        entry.configure(state="disabled" if busy else "normal")
        paste_button.configure(state="disabled" if busy else "normal")
        submit.configure(
            text="Заменить токен" if configured else "Сохранить на устройстве",
            state="normal" if not busy and agreement.get() else "disabled",
        )
        status.set(app.MESSAGES[app.status()])

    def perform(fn, *args):
        nonlocal busy
        if busy:
            return
        busy = True
        notice.set("Пожалуйста, подождите…")
        update()
        future = pool.submit(fn, *args)

        def finish():
            nonlocal busy
            if not future.done():
                root.after(100, finish)
                return
            try:
                notice.set(future.result())
            except StorageError:
                notice.set(app.MESSAGES["locked"])
            except Exception:
                notice.set(app.MESSAGES["error"])
            busy = False
            agreement.set(False)
            update()

        root.after(100, finish)

    def save():
        value = entry.get().strip()
        if not valid(value):
            notice.set("Введите или вставьте refresh-токен БКС без пробелов.")
            entry.focus_set()
            return
        entry.delete(0, "end")
        perform(configure, Path(location.get()), value, agreement.get())

    def confirm():
        if messagebox.askyesno(
            "Забыть токен",
            "Остановить фоновое подключение и удалить ключ и зашифрованный файл с этого устройства?",
            parent=root,
        ):
            perform(forget)

    def tick():
        if not busy:
            update()
        root.after(1200, tick)

    label(0, text="БКС   /   МОСБИРЖА", font=(family, 11, "bold"))
    label(1, text="Автоподключение котировок", font=(family, 20, "bold"))
    label(2, textvariable=status)
    ttk.Separator(box).grid(row=3, columnspan=2, sticky="ew", pady=12)
    label(4, text="Refresh-токен БКС с правами «Только для чтения»")
    entry, paste_button = token_field(box, notice)
    label(6, text="Зашифрованный файл на этом устройстве")
    path = ttk.Entry(box, textvariable=location, state="readonly", width=38)
    path.grid(row=7, column=0, sticky="ew", ipady=3)
    select = ttk.Button(box, text="Выбрать…", command=choose)
    select.grid(row=7, column=1, padx=(10, 0))
    label(
        8,
        text="Файл сохраняется сразу, даже без сети. FinAgent проверит токен у БКС в фоне. Выберите папку без облачной синхронизации.",
    )
    ttk.Checkbutton(
        box,
        text="Разрешаю FinAgent читать и обновлять этот файл",
        variable=agreement,
        command=update,
    ).grid(row=9, columnspan=2, sticky="w", pady=10)
    submit = ttk.Button(box, command=save)
    submit.grid(row=10, columnspan=2, sticky="ew", ipady=5)
    label(11, textvariable=notice)
    actions = ttk.Frame(box)
    actions.grid(row=12, columnspan=2, sticky="ew", pady=(6, 0))
    remove = ttk.Button(actions, text="Забыть токен", command=confirm)
    remove.pack(side="left")
    retry = ttk.Button(
        actions, text="Переподключить", command=lambda: perform(reconnect)
    )
    retry.pack(side="left", padx=8)
    ttk.Button(
        actions, text="Закрыть", command=lambda: None if busy else root.destroy()
    ).pack(side="right")
    root.protocol("WM_DELETE_WINDOW", lambda: None if busy else root.destroy())
    tick()
    entry.focus_set()
    root.mainloop()
    pool.shutdown(wait=False)
