"""Оконный интерфейс WmD Editor (CustomTkinter)."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from . import index as id_index_mod
from . import settings as settings_mod
from .constants import DEFAULT_TYPE, VALID_TYPES
from .engine import Engine, EngineError

APP_TITLE = "WmD Editor — перенос объектов между модами"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class WmdApp(ctk.CTk):
    def __init__(
        self, backups_dir: Path | None = None, settings_path: Path | None = None
    ) -> None:
        super().__init__()
        self.backups_dir = backups_dir
        self.settings_path = (
            Path(settings_path) if settings_path is not None else settings_mod.default_settings_path()
        )

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title(APP_TITLE)
        self.geometry("940x660")
        self.minsize(760, 520)

        self.source_var = tk.StringVar()
        self.target_var = tk.StringVar()
        self.type_var = tk.StringVar(value=DEFAULT_TYPE)
        self.status_var = tk.StringVar(value="Выберите папки «Откуда» и «Куда».")

        self.engine: Engine | None = None
        self.id_index: dict[str, list[str]] | None = None
        self.app_state = "idle"  # idle | loading | ready | transferring | applying

        self._ui_queue: "queue.Queue[tuple]" = queue.Queue()
        self._load_token = 0
        self._search_seq = 0

        self._popup: tk.Toplevel | None = None
        self._popup_listbox: tk.Listbox | None = None
        self._popup_items: list[str] = []

        self._build_ui()
        self._update_controls()

        loaded_settings = settings_mod.load_settings(self.settings_path)
        if loaded_settings.source or loaded_settings.target:
            self.source_var.set(loaded_settings.source)
            self.target_var.set(loaded_settings.target)
            self._append_log("Пути загружены из settings.ini.")
        else:
            self._append_log("Выберите папки «Откуда» и «Куда». Загрузка начнётся автоматически.")

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Button-1>", self._on_root_click, add="+")
        self._poll_id = self.after(50, self._poll_queue)

        if self.source_var.get().strip() and self.target_var.get().strip():
            self._start_load()

    # ------------------------------ UI ------------------------------

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)

        # Строка «Откуда»
        source_row = ctk.CTkFrame(self, fg_color="transparent")
        source_row.grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 4))
        source_row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(source_row, text="Откуда:", width=72, anchor="w").grid(
            row=0, column=0, padx=(0, 8)
        )
        self.source_entry = ctk.CTkEntry(
            source_row, textvariable=self.source_var, placeholder_text="Папка INI мода-источника"
        )
        self.source_entry.grid(row=0, column=1, sticky="ew")
        self.source_btn = ctk.CTkButton(
            source_row, text="Обзор…", width=96, command=lambda: self._choose_path("source")
        )
        self.source_btn.grid(row=0, column=2, padx=(8, 0))

        # Строка «Куда»
        target_row = ctk.CTkFrame(self, fg_color="transparent")
        target_row.grid(row=1, column=0, sticky="ew", padx=14, pady=4)
        target_row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(target_row, text="Куда:", width=72, anchor="w").grid(
            row=0, column=0, padx=(0, 8)
        )
        self.target_entry = ctk.CTkEntry(
            target_row, textvariable=self.target_var, placeholder_text="Папка INI целевого мода"
        )
        self.target_entry.grid(row=0, column=1, sticky="ew")
        self.target_btn = ctk.CTkButton(
            target_row, text="Обзор…", width=96, command=lambda: self._choose_path("target")
        )
        self.target_btn.grid(row=0, column=2, padx=(8, 0))

        # Строка ввода: ID, Тип, кнопки
        input_row = ctk.CTkFrame(self, fg_color="transparent")
        input_row.grid(row=2, column=0, sticky="ew", padx=14, pady=(10, 4))
        input_row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(input_row, text="ID:", width=46, anchor="w").grid(
            row=0, column=0, padx=(0, 8)
        )
        self.id_entry = ctk.CTkEntry(
            input_row, textvariable=tk.StringVar(), placeholder_text="Начните вводить ID (от 3 символов)"
        )
        self.id_entry.grid(row=0, column=1, sticky="ew", padx=(0, 12))

        ctk.CTkLabel(input_row, text="Тип:", width=40, anchor="w").grid(row=0, column=2, padx=(0, 6))
        self.type_combo = ctk.CTkComboBox(
            input_row,
            values=VALID_TYPES,
            variable=self.type_var,
            width=150,
            state="readonly",
            command=lambda _value: self._on_type_changed(),
        )
        self.type_combo.grid(row=0, column=3, padx=(0, 12))

        self.transfer_btn = ctk.CTkButton(
            input_row, text="Перенести", width=120, command=self._on_transfer
        )
        self.transfer_btn.grid(row=0, column=4, padx=(0, 8))

        self.apply_btn = ctk.CTkButton(
            input_row,
            text="Применить файлы",
            width=150,
            fg_color="#2f7d4f",
            hover_color="#276a43",
            command=self._on_apply,
        )
        self.apply_btn.grid(row=0, column=5)

        # Статус
        self.status_label = ctk.CTkLabel(
            self, textvariable=self.status_var, anchor="w", text_color="#9fc5ff"
        )
        self.status_label.grid(row=3, column=0, sticky="ew", padx=16, pady=(6, 2))

        # Лог
        self.log_box = ctk.CTkTextbox(self, state="disabled", wrap="word")
        self.log_box.grid(row=4, column=0, sticky="nsew", padx=14, pady=(4, 14))

        # Привязки поля ID и поп-апа
        self.id_entry.bind("<KeyRelease>", self._on_id_key_release)
        self.id_entry.bind("<Down>", self._popup_down)
        self.id_entry.bind("<Up>", self._popup_up)
        self.id_entry.bind("<Return>", self._popup_enter)
        self.id_entry.bind("<Escape>", self._popup_escape)

    # --------------------------- вспомогательное ---------------------------

    def _append_log(self, message: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", message + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _poll_queue(self) -> None:
        try:
            while True:
                event = self._ui_queue.get_nowait()
                self._handle_event(event)
        except queue.Empty:
            pass
        except tk.TclError:
            return
        try:
            self._poll_id = self.after(50, self._poll_queue)
        except tk.TclError:
            pass

    def _handle_event(self, event: tuple) -> None:
        kind = event[0]
        if kind == "log":
            self._append_log(event[1])
        elif kind == "load_done":
            self._handle_load_done(event[1], event[2], event[3], event[4])
        elif kind == "load_error":
            self._handle_load_error(event[1], event[2])
        elif kind == "suggestions":
            self._handle_suggestions(event[1], event[2])
        elif kind == "transfer_done":
            self._handle_transfer_done(event[1])
        elif kind == "transfer_error":
            self._handle_transfer_error(event[1])
        elif kind == "apply_done":
            self._handle_apply_done(event[1])
        elif kind == "apply_error":
            self._handle_apply_error(event[1])

    def _update_controls(self) -> None:
        ready = self.app_state == "ready"
        idle = self.app_state in ("idle", "ready")

        for btn in (self.source_btn, self.target_btn):
            btn.configure(state="normal" if idle else "disabled")
        self.id_entry.configure(state="normal" if ready else "disabled")
        self.type_combo.configure(state="readonly" if ready else "disabled")
        self.transfer_btn.configure(state="normal" if ready else "disabled")
        self.apply_btn.configure(state="normal" if ready else "disabled")

    def _invalidate_search(self) -> None:
        self._search_seq += 1
        self._hide_popup()

    def _save_settings(self) -> None:
        try:
            settings_mod.save_settings(
                self.source_var.get().strip(),
                self.target_var.get().strip(),
                path=self.settings_path,
            )
        except OSError as exc:
            self._append_log(f"[ВНИМАНИЕ] Не удалось сохранить settings.ini: {exc}")

    def _engine_has_pending(self) -> bool:
        if self.engine is None:
            return False
        return (
            self.engine.has_staged_data()
            or bool(self.engine.accepted)
            or bool(self.engine.pending)
        )

    # --------------------------- выбор путей ---------------------------

    def _choose_path(self, which: str) -> None:
        if self.app_state not in ("idle", "ready"):
            return
        var = self.source_var if which == "source" else self.target_var
        label = "Откуда" if which == "source" else "Куда"
        current = var.get().strip()
        initial = current if current and Path(current).is_dir() else str(PROJECT_ROOT)

        chosen = filedialog.askdirectory(
            parent=self, initialdir=initial, title=f"Выберите папку INI ({label})"
        )
        if not chosen:
            return
        chosen = str(Path(chosen))
        if chosen == current:
            if self.engine is None and self.app_state == "idle" and self.source_var.get().strip() and self.target_var.get().strip():
                self._start_load()
            return

        if self._engine_has_pending():
            if not messagebox.askyesno(
                "Подтверждение",
                "Неприменённые переносы будут потеряны. Продолжить?",
                parent=self,
            ):
                return

        self._invalidate_search()
        if self.engine is not None:
            try:
                self.engine.discard_staged()
            except OSError as exc:
                self._append_log(f"[ВНИМАНИЕ] Не удалось очистить .Editor: {exc}")

        self.engine = None
        self.id_index = None
        self.app_state = "idle"
        self._load_token += 1
        var.set(chosen)
        self._save_settings()
        self._append_log(f"Путь «{label}»: {chosen}")
        self._update_controls()

        if self.source_var.get().strip() and self.target_var.get().strip():
            self._start_load()
        else:
            self.status_var.set("Выберите папки «Откуда» и «Куда».")

    # ----------------------------- загрузка -----------------------------

    def _start_load(self) -> None:
        source = self.source_var.get().strip()
        target = self.target_var.get().strip()
        if not source or not target:
            return
        self._load_token += 1
        token = self._load_token
        self.engine = None
        self.id_index = None
        self.app_state = "loading"
        self._invalidate_search()
        self._update_controls()
        self.status_var.set("Загрузка модов…")
        self._append_log(f"Загрузка модов: Откуда = {source}; Куда = {target}")

        def work() -> None:
            try:
                eng = Engine(Path(source), Path(target), backups_dir=self.backups_dir)
                stats = eng.load(log=lambda message: self._ui_queue.put(("log", message)))
                idx = id_index_mod.build_id_index(Path(source))
                self._ui_queue.put(("load_done", token, eng, stats, idx))
            except Exception as exc:  # noqa: BLE001 - ошибка должна попасть в лог
                self._ui_queue.put(("load_error", token, str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def _handle_load_done(self, token: int, eng: Engine, stats, idx) -> None:
        if token != self._load_token:
            return
        try:
            if eng.has_staged_data():
                eng.discard_staged()
                self._append_log("Старые подготовленные файлы в .Editor целевого мода очищены.")
        except OSError as exc:
            self._append_log(f"[ВНИМАНИЕ] Не удалось очистить .Editor: {exc}")

        self.engine = eng
        self.id_index = idx
        self.app_state = "ready"
        self._update_controls()
        self.status_var.set("Готово к работе.")
        self._append_log("Загрузка завершена. Можно переносить объекты.")
        try:
            self.id_entry.focus_set()
        except tk.TclError:
            pass

    def _handle_load_error(self, token: int, message: str) -> None:
        if token != self._load_token:
            return
        self.engine = None
        self.id_index = None
        self.app_state = "idle"
        self._update_controls()
        self.status_var.set("Ошибка загрузки — выберите пути ещё раз.")
        self._append_log(f"[ОШИБКА] {message}")

    # --------------------------- подсказки ID ---------------------------

    def _on_type_changed(self) -> None:
        if self.app_state != "ready":
            return
        self._hide_popup()
        self._schedule_search()

    def _on_id_key_release(self, event) -> None:
        if event.keysym in ("Up", "Down", "Return", "Escape", "Tab", "ISO_Left_Tab"):
            return
        if self.app_state != "ready":
            return
        self._schedule_search()

    def _schedule_search(self) -> None:
        self._search_seq += 1
        seq = self._search_seq
        self._hide_popup()

        query = self.id_entry.get().strip()
        if self.app_state != "ready" or self.id_index is None or len(query) < 3:
            return

        idx = self.id_index
        type_key = self.type_var.get() or DEFAULT_TYPE

        def work() -> None:
            try:
                items = id_index_mod.find_suggestions(idx, type_key, query)
            except Exception:  # noqa: BLE001
                items = []
            self._ui_queue.put(("suggestions", seq, items))

        threading.Thread(target=work, daemon=True).start()

    def _handle_suggestions(self, seq: int, items: list[str]) -> None:
        if seq != self._search_seq or self.app_state != "ready":
            return
        if not items:
            self._hide_popup()
            return
        self._show_popup(items)

    def _show_popup(self, items: list[str]) -> None:
        self._hide_popup()
        self._popup_items = list(items)

        popup = tk.Toplevel(self)
        popup.wm_overrideredirect(True)
        popup.configure(bg="#3a3a3a")

        rows = min(len(self._popup_items), 8)
        row_height = 22
        width = max(self.id_entry.winfo_width(), 240)
        height = rows * row_height + 4
        x = self.id_entry.winfo_rootx()
        y = self.id_entry.winfo_rooty() + self.id_entry.winfo_height() + 1
        popup.geometry(f"{int(width)}x{int(height)}+{int(x)}+{int(y)}")

        listbox = tk.Listbox(
            popup,
            bg="#2b2b2b",
            fg="#f0f0f0",
            selectbackground="#1f6aa5",
            selectforeground="#ffffff",
            activestyle="none",
            highlightthickness=0,
            borderwidth=0,
            font=("Segoe UI", 10),
            exportselection=False,
            takefocus=0,
        )
        listbox.pack(fill="both", expand=True)
        for item in self._popup_items:
            listbox.insert("end", item)
        listbox.bind("<ButtonRelease-1>", self._popup_click)
        popup.lift()

        self._popup = popup
        self._popup_listbox = listbox

    def _hide_popup(self) -> None:
        if self._popup is not None:
            try:
                self._popup.destroy()
            except tk.TclError:
                pass
        self._popup = None
        self._popup_listbox = None
        self._popup_items = []

    def _popup_visible(self) -> bool:
        return self._popup is not None and self._popup_listbox is not None

    def _select_popup_item(self, item: str) -> None:
        self._hide_popup()
        self._search_seq += 1  # отменяем возможные незавершённые поиски
        self.id_entry.delete(0, "end")
        self.id_entry.insert(0, item)
        self.id_entry.icursor("end")
        try:
            self.id_entry.focus_set()
        except tk.TclError:
            pass

    def _popup_click(self, _event):
        if not self._popup_visible():
            return "break"
        lb = self._popup_listbox
        assert lb is not None
        index = lb.nearest(_event.y)
        if 0 <= index < len(self._popup_items):
            self._select_popup_item(self._popup_items[index])
        return "break"

    def _popup_down(self, _event):
        if not self._popup_visible():
            return None
        lb = self._popup_listbox
        assert lb is not None
        selection = lb.curselection()
        if selection:
            index = min(selection[0] + 1, len(self._popup_items) - 1)
        else:
            index = 0
        lb.selection_clear(0, "end")
        lb.selection_set(index)
        lb.activate(index)
        lb.see(index)
        return "break"

    def _popup_up(self, _event):
        if not self._popup_visible():
            return None
        lb = self._popup_listbox
        assert lb is not None
        selection = lb.curselection()
        if selection:
            index = max(selection[0] - 1, 0)
        else:
            index = len(self._popup_items) - 1
        lb.selection_clear(0, "end")
        lb.selection_set(index)
        lb.activate(index)
        lb.see(index)
        return "break"

    def _popup_enter(self, _event):
        if not self._popup_visible():
            return None
        lb = self._popup_listbox
        assert lb is not None
        selection = lb.curselection()
        if selection:
            self._select_popup_item(self._popup_items[selection[0]])
            return "break"
        return None

    def _popup_escape(self, _event):
        if self._popup_visible():
            self._hide_popup()
            return "break"
        return None

    def _on_root_click(self, event) -> None:
        if not self._popup_visible():
            return
        widget = self.winfo_containing(event.x_root, event.y_root)
        if widget is None:
            self._hide_popup()
            return
        if widget is self._popup_listbox:
            return
        if str(widget).startswith(str(self.id_entry)):
            return
        self._hide_popup()

    # ----------------------------- перенос -----------------------------

    def _on_transfer(self) -> None:
        if self.app_state != "ready" or self.engine is None:
            return
        self._invalidate_search()
        object_id = self.id_entry.get().strip()
        type_key = self.type_var.get() or DEFAULT_TYPE
        if not object_id:
            self._append_log("[ОШИБКА] Введите ID объекта.")
            try:
                self.id_entry.focus_set()
            except tk.TclError:
                pass
            return

        self.app_state = "transferring"
        self._update_controls()
        self.status_var.set(f"Перенос «{object_id}» ({type_key})…")
        self._append_log(f"Перенос «{object_id}» ({type_key})…")

        eng = self.engine

        def work() -> None:
            try:
                result = eng.transfer(
                    object_id, type_key, log=lambda message: self._ui_queue.put(("log", message))
                )
                self._ui_queue.put(("transfer_done", result))
            except EngineError as exc:
                self._ui_queue.put(("transfer_error", str(exc)))
            except Exception as exc:  # noqa: BLE001
                self._ui_queue.put(("transfer_error", f"Непредвиденная ошибка: {exc}"))

        threading.Thread(target=work, daemon=True).start()

    def _handle_transfer_done(self, result) -> None:
        self.app_state = "ready"
        self._update_controls()
        if result.added:
            self._append_log(f"Перенос завершён: добавлено элементов — {len(result.added)}.")
        elif result.skipped:
            self._append_log("Перенос завершён: новых элементов не добавлено.")
        else:
            self._append_log("Перенос завершён: ничего не добавлено.")
        if result.warnings:
            self._append_log(f"Предупреждений при переносе: {len(result.warnings)}.")
        if self.engine is not None and self.engine.has_staged_data():
            self.status_var.set("Есть подготовленные файлы — нажмите «Применить файлы».")
        else:
            self.status_var.set("Готово к работе.")
        try:
            self.id_entry.focus_set()
            self.id_entry.select_range(0, "end")
        except tk.TclError:
            pass

    def _handle_transfer_error(self, message: str) -> None:
        self.app_state = "ready"
        self._update_controls()
        self.status_var.set("Ошибка переноса — подробности в логе.")
        self._append_log(f"[ОШИБКА] {message}")

    # ---------------------------- применение ----------------------------

    def _on_apply(self) -> None:
        if self.app_state != "ready" or self.engine is None:
            return
        self._invalidate_search()
        if not self.engine.has_staged_data():
            self._append_log(
                "Нет подготовленных файлов для применения. Сначала нажмите «Перенести»."
            )
            return

        if not messagebox.askyesno(
            "Применить файлы",
            "Применить подготовленные файлы к целевому моду?\n\n"
            "Перед изменениями будет создан архивный бэкап в папке backups/.",
            parent=self,
        ):
            return

        self.app_state = "applying"
        self._update_controls()
        self.status_var.set("Применение файлов…")
        self._append_log("Применение файлов…")

        eng = self.engine

        def work() -> None:
            try:
                result = eng.apply_files(
                    log=lambda message: self._ui_queue.put(("log", message))
                )
                self._ui_queue.put(("apply_done", result))
            except EngineError as exc:
                self._ui_queue.put(("apply_error", str(exc)))
            except Exception as exc:  # noqa: BLE001
                self._ui_queue.put(("apply_error", f"Непредвиденная ошибка: {exc}"))

        threading.Thread(target=work, daemon=True).start()

    def _handle_apply_done(self, result) -> None:
        self.app_state = "ready"
        self._update_controls()
        self.status_var.set("Готово к работе.")
        self._append_log(f"Применение завершено. Бэкап: {result.archive}")
        self._append_log(
            f"Изменено INI-файлов: {len(result.ini_files)}; скопировано файлов: {len(result.asset_files)}."
        )
        try:
            self.id_entry.focus_set()
        except tk.TclError:
            pass

    def _handle_apply_error(self, message: str) -> None:
        self.app_state = "ready"
        self._update_controls()
        self.status_var.set("Ошибка применения — подробности в логе.")
        self._append_log(f"[ОШИБКА] {message}")

    # ------------------------------ закрытие ------------------------------

    def _on_close(self) -> None:
        if self.app_state in ("loading", "transferring", "applying"):
            messagebox.showinfo(
                "Подождите",
                "Дождитесь завершения текущей операции, затем закройте программу.",
                parent=self,
            )
            return
        if self._engine_has_pending():
            if not messagebox.askyesno(
                "Выход",
                "Есть неприменённые переносы. Закрыть программу и потерять их?",
                parent=self,
            ):
                return
        if self.engine is not None:
            try:
                self.engine.discard_staged()
            except OSError:
                pass
        self._hide_popup()
        try:
            self.after_cancel(self._poll_id)
        except (tk.TclError, ValueError):
            pass
        self.destroy()


def main() -> None:
    app = WmdApp()
    app.mainloop()


if __name__ == "__main__":
    main()
