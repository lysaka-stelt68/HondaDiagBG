"""Страница „Отчет“: преглед и запис на диагностичен отчет (HTML и TXT)."""
from __future__ import annotations

import os
import time
import webbrowser
from tkinter import filedialog

import customtkinter as ctk

from ..paths import reports_dir
from ..report import build_report, render_html, render_text
from . import theme as T


class ReportPage(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self._text = ""
        self._html = ""
        self.last_path: str | None = None
        self._build()

    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        bar = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        bar.grid_columnconfigure(0, weight=1)
        row = ctk.CTkFrame(bar, fg_color="transparent")
        row.grid(row=0, column=0, sticky="ew", padx=12, pady=10)
        T.secondary_btn(row, "Обнови", self.refresh, width=100).pack(side="left", padx=(0, 8))
        self.btn_html = T.primary_btn(row, "Запази HTML…", self._save_html, width=150)
        self.btn_html.pack(side="left", padx=(0, 8))
        T.secondary_btn(row, "Запази TXT…", self._save_txt, width=130).pack(side="left", padx=(0, 8))
        self.btn_open = T.secondary_btn(row, "Отвори в браузър", self._open_last, width=160)
        self.btn_open.pack(side="left", padx=(0, 8))
        self.btn_open.configure(state="disabled")
        self.lbl_path = ctk.CTkLabel(row, text=f"Папка по подразбиране: {reports_dir()}", font=T.fnt(11),
                                     text_color=T.MUTED, anchor="e")
        self.lbl_path.pack(side="right", padx=(10, 0))
        ctk.CTkLabel(
            bar, text="Отчетът съдържа VIN, данните за връзката, OBD-II кодовете с описания, готовността на мониторите, "
                      "freeze frame и всички сканирани Honda модули с техните кодове и идентификация. HTML файлът е готов "
                      "за печат или изпращане по имейл.",
            font=T.fnt(11), text_color=T.DIM, anchor="w", justify="left", wraplength=800,
        ).grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 10))

        card = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        card.grid(row=1, column=0, sticky="nsew")
        card.grid_rowconfigure(0, weight=1)
        card.grid_columnconfigure(0, weight=1)
        self.txt = ctk.CTkTextbox(card, fg_color="#12151B", text_color="#D5DBE6", font=ctk.CTkFont(family=T.MONO, size=11),
                                  wrap="none", corner_radius=8, border_width=1, border_color=T.BORDER)
        self.txt.grid(row=0, column=0, sticky="nsew", padx=(10, 4), pady=(10, 4))
        self.hsb = ctk.CTkScrollbar(card, orientation="horizontal", command=self._xview, height=12,
                                    button_color=T.CARD3, button_hover_color="#3A4252")
        self.hsb.grid(row=1, column=0, sticky="ew", padx=(10, 4), pady=(0, 8))
        try:
            self.txt._textbox.configure(xscrollcommand=self.hsb.set)  # noqa: SLF001
        except Exception:  # noqa: BLE001
            pass

    def _xview(self, *args) -> None:
        try:
            self.txt._textbox.xview(*args)  # noqa: SLF001
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------- съдържание
    def refresh(self) -> None:
        data = build_report(self.app.backend)
        self._text = render_text(data)
        self._html = render_html(data)
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", self._text)
        self.txt.configure(state="disabled")

    def _default_name(self, ext: str) -> str:
        return "HondaDiag_отчет_" + time.strftime("%Y%m%d_%H%M") + ext

    def _save_html(self) -> None:
        self.refresh()
        path = filedialog.asksaveasfilename(
            parent=self, title="Запази HTML отчет", initialdir=str(reports_dir()),
            initialfile=self._default_name(".html"), defaultextension=".html",
            filetypes=[("HTML отчет", "*.html"), ("Всички файлове", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self._html)
        except OSError as exc:
            self.app.show_error("Грешка при запис", exc)
            return
        self._saved(path, "HTML")
        self._open_last()

    def _save_txt(self) -> None:
        self.refresh()
        path = filedialog.asksaveasfilename(
            parent=self, title="Запази TXT отчет", initialdir=str(reports_dir()),
            initialfile=self._default_name(".txt"), defaultextension=".txt",
            filetypes=[("Текстов файл", "*.txt"), ("Всички файлове", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self._text)
        except OSError as exc:
            self.app.show_error("Грешка при запис", exc)
            return
        self._saved(path, "TXT")

    def _saved(self, path: str, kind: str) -> None:
        self.last_path = path
        self.btn_open.configure(state="normal")
        self.lbl_path.configure(text=f"Запазен {kind}: {path}", text_color=T.OK)
        self.app.log(f"Отчетът е записан: {path}")

    def _open_last(self) -> None:
        if not self.last_path:
            return
        try:
            if self.last_path.lower().endswith((".html", ".htm")):
                webbrowser.open("file:///" + self.last_path.replace("\\", "/"))
            else:
                os.startfile(self.last_path)  # noqa: S606
        except Exception as exc:  # noqa: BLE001
            self.app.show_error("Не мога да отворя файла", exc)

    def on_show(self) -> None:
        self.refresh()
