"""Страница „Модули (Honda)“: сканиране на 29-битов CAN, идентификация, кодове и изчистване."""
from __future__ import annotations

import threading
import time
import tkinter as tk

import customtkinter as ctk

from ..dtc_lookup import lookup_dtc
from ..service import Cancelled
from . import theme as T
from .widgets import ask_confirm, make_tree

_KIND_BG = {"confirmed": "Потвърден", "pending": "Чакащ", "stored": "Запомнен", "incomplete": "Непълен"}


class ModulesPage(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.mods: list = []
        self.selected = None
        self.scanning = False
        self._scan_event: threading.Event | None = None
        self._pending_ident: set[int] = set()
        self._actions_busy = False
        self._build()

    # ------------------------------------------------------------- изграждане
    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text="ПЪЛНО СКАНИРАНЕ НА МОДУЛИТЕ (HONDA UDS, 29-БИТОВ CAN)", font=T.fnt(10, "bold"),
                     text_color=T.MUTED, anchor="w").grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 2))
        ctk.CTkLabel(
            top,
            text="Програмата събужда модулите (TesterPresent), проверява адресите на Honda, разпознава всеки модул по "
                 "неговите DID правила (двигател, CVT, ABS/VSA, EPS, SRS, табло и др.) и чете кодовете за неизправности. "
                 "Работи на автомобили с 29-битов CAN (приблизително 2008 г. нататък); по-старите модели с K-line/DIAG-H "
                 "отговарят само на стандартния OBD-II (страница „Грешки“).",
            font=T.fnt(11), text_color=T.MUTED, anchor="w", justify="left", wraplength=930,
        ).grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))
        ctl = ctk.CTkFrame(top, fg_color="transparent")
        ctl.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 6))
        self.btn_scan = T.primary_btn(ctl, "Сканирай модулите", self.start_scan, width=180)
        self.btn_scan.pack(side="left", padx=(0, 10))
        self.var_full = tk.BooleanVar(value=False)
        self.chk_full = ctk.CTkCheckBox(
            ctl, text="Пълен обхват 0x00–0xFF (бавно)", variable=self.var_full,
            font=T.fnt(12), text_color=T.TEXT, fg_color=T.ACCENT, hover_color=T.ACCENT_HOVER,
            border_color="#4A5262", checkbox_width=18, checkbox_height=18, corner_radius=4)
        self.chk_full.pack(side="left", padx=(0, 12))
        self.btn_cancel = T.secondary_btn(ctl, "Спри", self.cancel_scan, width=80)
        self.btn_cancel.pack(side="left", padx=(0, 12))
        self.btn_cancel.configure(state="disabled")
        self.progress = ctk.CTkProgressBar(ctl, width=190, height=10, progress_color=T.ACCENT, fg_color=T.CARD3)
        self.progress.set(0)
        self.progress.pack(side="left", padx=(0, 12))
        self.lbl_status = ctk.CTkLabel(top, text="Няма сканиране.", font=T.fnt(11), text_color=T.MUTED, anchor="w",
                                       justify="left")
        self.lbl_status.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 12))

        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=1, column=0, sticky="nsew")
        main.grid_rowconfigure(0, weight=1)
        main.grid_columnconfigure(0, weight=5, uniform="modcols")
        main.grid_columnconfigure(1, weight=6, uniform="modcols")

        # списък с модули
        left = ctk.CTkFrame(main, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.grid_rowconfigure(1, weight=1)
        left.grid_columnconfigure(0, weight=1)
        lhead = ctk.CTkFrame(left, fg_color="transparent")
        lhead.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 4))
        ctk.CTkLabel(lhead, text="ОТКРИТИ МОДУЛИ", font=T.fnt(10, "bold"), text_color=T.MUTED).pack(side="left")
        self.lbl_count = ctk.CTkLabel(lhead, text="", font=T.fnt(11), text_color=T.MUTED)
        self.lbl_count.pack(side="right")
        f1, self.tree = make_tree(left, [
            ("addr", "Адрес", 60, "w", False),
            ("title", "Модул", 250, "w", True),
            ("codes", "Кодове", 64, "center", False),
        ], height=14)
        f1.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 6))
        self.tree.tag_configure("muted", foreground=T.MUTED)
        self.tree.tag_configure("has", foreground=T.TEXT)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        ctk.CTkLabel(left, text="Изберете модул, за да видите идентификацията и кодовете му.\n"
                                "Кодовете се четат с UDS 0x19, изчистват се с UDS 0x14 (само за избрания модул).",
                     font=T.fnt(11), text_color=T.DIM, justify="left", anchor="w").grid(
            row=2, column=0, sticky="ew", padx=14, pady=(0, 10))

        # подробности
        right = ctk.CTkScrollableFrame(main, fg_color=T.CARD, corner_radius=12, border_width=1,
                                       border_color=T.BORDER, scrollbar_button_color=T.CARD3,
                                       scrollbar_button_hover_color="#3A4252")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        self.lbl_title = ctk.CTkLabel(right, text="Няма избран модул", font=T.fnt(18, "bold"), text_color=T.TEXT,
                                      anchor="w", justify="left", wraplength=425)
        self.lbl_title.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 2))
        self.lbl_sub = ctk.CTkLabel(right, text="Сканирайте модулите, за да започнете.", font=T.fnt(11),
                                    text_color=T.MUTED, anchor="w", justify="left", wraplength=425)
        self.lbl_sub.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))
        ctk.CTkLabel(right, text="ИДЕНТИФИКАЦИЯ", font=T.fnt(10, "bold"), text_color=T.MUTED, anchor="w").grid(
            row=2, column=0, sticky="ew", padx=16, pady=(4, 0))
        self.lbl_ident = ctk.CTkLabel(right, text="—", font=T.fnt(12), text_color="#C9D0DC", anchor="w",
                                      justify="left", wraplength=425)
        self.lbl_ident.grid(row=3, column=0, sticky="ew", padx=16, pady=(2, 8))
        btns = ctk.CTkFrame(right, fg_color="transparent")
        btns.grid(row=4, column=0, sticky="ew", padx=12, pady=(0, 8))
        self.btn_read = T.primary_btn(btns, "Прочети кодовете", self._read_codes, width=134, height=34)
        self.btn_read.pack(side="left", padx=(0, 6))
        self.btn_clear = T.danger_btn(btns, "Изчисти кодовете…", self._clear_codes, width=142, height=34)
        self.btn_clear.pack(side="left", padx=(0, 6))
        self.btn_ident = T.secondary_btn(btns, "Идентификация", self._ident_clicked, width=112, height=34)
        self.btn_ident.pack(side="left")
        ctk.CTkLabel(right, text="КОДОВЕ ЗА НЕИЗПРАВНОСТИ НА МОДУЛА", font=T.fnt(10, "bold"), text_color=T.MUTED,
                     anchor="w").grid(row=5, column=0, sticky="ew", padx=16, pady=(4, 2))
        f2, self.dtc_tree = make_tree(right, [
            ("code", "Код", 92, "w", False),
            ("kind", "Състояние", 92, "w", False),
            ("desc", "Описание", 280, "w", True),
        ], height=9, hscroll=True)
        f2.grid(row=6, column=0, sticky="ew", padx=8, pady=(0, 4))
        self.dtc_tree.tag_configure("confirmed", foreground="#FF7B7F")
        self.dtc_tree.tag_configure("pending", foreground=T.WARN)
        self.dtc_tree.tag_configure("stored", foreground=T.YELLOW)
        self.dtc_tree.tag_configure("incomplete", foreground=T.MUTED)
        self.dtc_tree.tag_configure("muted", foreground=T.MUTED)
        self.dtc_tree.tag_configure("ok", foreground=T.OK)
        self.dtc_tree.bind("<<TreeviewSelect>>", self._on_dtc_select)
        self.lbl_flags = ctk.CTkLabel(right, text="", font=T.fnt(11), text_color=T.MUTED, anchor="w",
                                      justify="left", wraplength=425)
        self.lbl_flags.grid(row=7, column=0, sticky="ew", padx=16, pady=(0, 14))
        self._update_detail_buttons()

    # ------------------------------------------------------------- помощни
    def _set_status(self, text: str, color: str | None = None) -> None:
        if len(text) > 150:
            text = text[:149] + "…"
        self.lbl_status.configure(text=text, text_color=color or T.MUTED)

    def _update_detail_buttons(self) -> None:
        state = "normal" if (self.selected is not None and not self.scanning and not self._actions_busy) else "disabled"
        for b in (self.btn_read, self.btn_clear, self.btn_ident):
            b.configure(state=state)

    def _clear_details(self, ident_text: str = "—") -> None:
        self.selected = None
        self.lbl_title.configure(text="Няма избран модул")
        self.lbl_sub.configure(text="Сканирайте модулите, за да започнете." if not self.mods else "Изберете модул от списъка.")
        self.lbl_ident.configure(text=ident_text)
        self.dtc_tree.delete(*self.dtc_tree.get_children())
        self.lbl_flags.configure(text="")
        self._update_detail_buttons()

    # ------------------------------------------------------------- сканиране
    def start_scan(self) -> None:
        if not self.app.require_connection():
            return
        if self.scanning:
            return
        self.app.stop_all_pollers()
        self.scanning = True
        self._scan_event = threading.Event()
        self.btn_scan.configure(state="disabled", text="Сканиране…")
        self.btn_cancel.configure(state="normal")
        self.progress.set(0)
        self._set_status("Стартуване на сканирането…")
        self._clear_details("Сканиране…")
        full = bool(self.var_full.get())
        ev = self._scan_event

        def cb(frac: float, text: str) -> None:
            self.app.post(self._scan_progress, frac, text)

        def fn():
            return self.app.backend.honda_scan(cb, ev, full)

        self.app.run_bg(fn, on_ok=self._scan_done, on_err=self._scan_failed)

    def cancel_scan(self) -> None:
        if self.scanning and self._scan_event is not None:
            self._scan_event.set()
            self.btn_cancel.configure(state="disabled")
            self._set_status("Спиране…")

    def _scan_progress(self, frac: float, text: str) -> None:
        if not self.scanning:
            return
        self.progress.set(frac)
        self._set_status(text)

    def _reset_scan_ui(self) -> None:
        self.scanning = False
        self._scan_event = None
        self.btn_scan.configure(state="normal", text="Сканирай модулите")
        self.btn_cancel.configure(state="disabled")
        self._update_detail_buttons()

    def _scan_done(self, mods) -> None:
        self._reset_scan_ui()
        self.progress.set(1.0)
        self.mods = list(mods)
        self._fill_list()
        if self.mods:
            self._set_status(f"Готово: открити {len(self.mods)} модула в " + time.strftime("%H:%M:%S"), T.OK)
            self.tree.selection_set("0")
            self.tree.focus("0")
            self.select_module(self.mods[0])
        else:
            self._set_status("Не са открити модули. Проверете контакта, адаптера и дали автомобилът е с CAN диагностика.", T.WARN)
            self._clear_details("Няма открити модули.")

    def _scan_failed(self, exc) -> None:
        self._reset_scan_ui()
        if isinstance(exc, Cancelled):
            self._set_status("Сканирането е прекъснато.", T.WARN)
            if self.mods:
                self._fill_list()
                self.tree.selection_set("0")
                self.select_module(self.mods[0])
            else:
                self._clear_details()
            return
        self._set_status(f"Грешка: {str(exc)[:80]}", T.DANGER)
        if self.mods:
            self._fill_list()
        else:
            self._clear_details()
        self.app.show_error("Грешка при сканиране на модулите", exc)

    def _fill_list(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for idx, m in enumerate(self.mods):
            if m.dtcs is None:
                codes = "грешка" if m.dtcs_error else "—"
            else:
                codes = str(len(m.dtcs))
            self.tree.insert("", "end", iid=str(idx), values=(m.address_text, m.title, codes),
                             tags=("has" if (m.dtcs and len(m.dtcs)) else "muted",))
        self.lbl_count.configure(text=f"{len(self.mods)} модула" if self.mods else "")

    def _update_row(self, mod) -> None:
        try:
            idx = self.mods.index(mod)
        except ValueError:
            return
        if not self.tree.exists(str(idx)):
            return
        codes = "—" if mod.dtcs is None else ("грешка" if mod.dtcs_error else str(len(mod.dtcs)))
        if mod.dtcs is None and not mod.dtcs_error:
            codes = "—"
        self.tree.item(str(idx), values=(mod.address_text, mod.title, codes),
                       tags=("has" if (mod.dtcs and len(mod.dtcs)) else "muted",))

    def _on_select(self, _event=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        try:
            mod = self.mods[int(sel[0])]
        except (ValueError, IndexError):
            return
        if mod is not self.selected:
            self.select_module(mod)

    # ------------------------------------------------------------- подробности
    def select_module(self, mod) -> None:
        self.selected = mod
        self.lbl_title.configure(text=f"{mod.address_text} — {mod.title}")
        types = ", ".join(mod.types) if mod.types else "непознат тип"
        mode = "функционална" if mod.mode == "functional" else "физическа"
        self.lbl_sub.configure(text=f"Типове: {types}  •  адресация: {mode}")
        self.lbl_flags.configure(text="")
        self._update_detail_buttons()
        if mod.ident is None and mod.address not in self._pending_ident:
            self.lbl_ident.configure(text="Четене на идентификацията…")
            self._identify(mod, silent=True)
        else:
            self._render_ident()
        self._render_dtcs()

    def _render_ident(self) -> None:
        mod = self.selected
        if mod is None:
            return
        if mod.address in self._pending_ident:
            self.lbl_ident.configure(text="Четене на идентификацията…")
            return
        if mod.ident:
            self.lbl_ident.configure(text="\n".join(f"{k}: {v}" for k, v in mod.ident.items()))
        else:
            self.lbl_ident.configure(text="Модулът не предоставя идентификационни данни (DID F187/F190 и др.).")

    def _render_dtcs(self) -> None:
        mod = self.selected
        self.dtc_tree.delete(*self.dtc_tree.get_children())
        self.lbl_flags.configure(text="")
        if mod is None:
            return
        if mod.dtcs_error:
            self.dtc_tree.insert("", "end", iid="msg", values=("—", "", "Грешка: " + mod.dtcs_error), tags=("muted",))
            return
        if mod.dtcs is None:
            self.dtc_tree.insert("", "end", iid="msg", values=("—", "", "Кодовете не са прочетени."), tags=("muted",))
            return
        if not mod.dtcs:
            self.dtc_tree.insert("", "end", iid="msg", values=("—", "", "Няма записани кодове за неизправности."), tags=("ok",))
            return
        for idx, d in enumerate(mod.dtcs):
            desc, src = lookup_dtc(d.code, d.failure_type, mod.db_systems)
            text = desc or "Няма описание в базата."
            if src:
                text += f"  [{src}]"
            self.dtc_tree.insert("", "end", iid=str(idx), values=(d.display, _KIND_BG.get(d.kind, d.kind), text),
                                 tags=(d.kind,))
        # пълното описание на първия код (колоната в таблицата може да е тясна)
        self.dtc_tree.selection_set("0")
        self._on_dtc_select()

    def _on_dtc_select(self, _event=None) -> None:
        mod = self.selected
        sel = self.dtc_tree.selection()
        if mod is None or mod.dtcs is None or not sel or sel[0] == "msg":
            self.lbl_flags.configure(text="")
            return
        try:
            d = mod.dtcs[int(sel[0])]
        except (ValueError, IndexError):
            return
        desc, _src = lookup_dtc(d.code, d.failure_type, mod.db_systems)
        flags = ", ".join(d.flags) if d.flags else "няма"
        text = f"{d.display}: {desc or 'няма описание'}\nФлагове: {flags}  •  статус 0x{d.status:02X}"
        self.lbl_flags.configure(text=text)

    def _identify(self, mod, silent: bool = False) -> None:
        if not self.app.backend.connected or mod.address in self._pending_ident:
            return
        self._pending_ident.add(mod.address)
        if self.selected is mod:
            self.lbl_ident.configure(text="Четене на идентификацията…")
        b = self.app.backend

        def ok(_res) -> None:
            self._pending_ident.discard(mod.address)
            if self.selected is mod:
                self._render_ident()

        def err(exc) -> None:
            self._pending_ident.discard(mod.address)
            if mod.ident is None:
                mod.ident = {}
            if self.selected is mod:
                self.lbl_ident.configure(text="Идентификацията не е налична." if silent else f"Грешка: {exc}")

        self.app.run_bg(lambda: b.honda_identify(mod), on_ok=ok, on_err=err)

    def _ident_clicked(self) -> None:
        mod = self.selected
        if mod is None:
            return
        # препрочитаме (изчистваме кеша)
        if mod.address in self._pending_ident:
            return
        mod.ident = None
        self._identify(mod, silent=False)

    def _read_codes(self) -> None:
        mod = self.selected
        if mod is None or self.scanning or self._actions_busy:
            return
        if not self.app.require_connection():
            return
        self.app.stop_all_pollers()
        self._actions_busy = True
        self._update_detail_buttons()
        self.lbl_flags.configure(text="Четене на кодовете…")
        b = self.app.backend

        def ok(res) -> None:
            self._actions_busy = False
            mod.dtcs = res
            mod.dtcs_error = None
            self._update_row(mod)
            if self.selected is mod:
                self._render_dtcs()
                self._update_detail_buttons()
            self._set_status(f"0x{mod.address:02X}: прочетени {len(res)} кода (" + time.strftime("%H:%M:%S") + ")", T.OK)

        def err(exc) -> None:
            self._actions_busy = False
            mod.dtcs_error = str(exc)
            self._update_row(mod)
            if self.selected is mod:
                self._render_dtcs()
                self._update_detail_buttons()
            self._set_status(f"Грешка при четене: {str(exc)[:70]}", T.DANGER)

        self.app.run_bg(lambda: b.honda_read_dtcs(mod), on_ok=ok, on_err=err)

    def _clear_codes(self) -> None:
        mod = self.selected
        if mod is None or self.scanning or self._actions_busy:
            return
        if not self.app.require_connection():
            return
        if not ask_confirm(
            self, "Изчистване на кодове на модул",
            f"Да се изчистят ли кодовете за неизправности на модул {mod.address_text} — {mod.title}?\n\n"
            "Изчистването се изпраща само към този модул (UDS 0x14 FF FF FF). Ще бъдат изтрити запомнените и чакащите "
            "кодове, а готовността на мониторите ще се нулира.\n\n"
            "Не изчиствайте кодовете, преди да сте отстранили причината за неизправността!",
            yes="Изчисти кодовете", no="Отказ"):
            return
        self.app.stop_all_pollers()
        self._actions_busy = True
        self._update_detail_buttons()
        self.lbl_flags.configure(text="Изчистване…")
        b = self.app.backend

        def ok(left) -> None:
            self._actions_busy = False
            self._update_row(mod)
            if self.selected is mod:
                self._render_dtcs()
                self._update_detail_buttons()
                if left:
                    self.lbl_flags.configure(
                        text=f"Изчистването е изпратено, но остават {len(left)} кода (постоянни или изискващи отстраняване на причината).")
                else:
                    self.lbl_flags.configure(text="Кодовете са изчистени успешно.")
            self._set_status(f"0x{mod.address:02X}: кодовете са изчистени (" + time.strftime("%H:%M:%S") + ")", T.OK)

        def err(exc) -> None:
            self._actions_busy = False
            self._update_detail_buttons()
            if self.selected is mod:
                self.lbl_flags.configure(text=f"Грешка: {exc}")
            self._set_status(f"Грешка при изчистване: {str(exc)[:70]}", T.DANGER)

        self.app.run_bg(lambda: b.honda_clear_dtcs(mod), on_ok=ok, on_err=err)

    # ------------------------------------------------------------- събития
    def on_show(self) -> None:
        b = self.app.backend
        if not b.connected:
            if self._actions_busy or self.scanning:
                return
            self._cancel_ui_on_disconnect()
        if not self.mods and b.modules:
            self.mods = list(b.modules)
            self._fill_list()
            self.tree.selection_set("0")
            self.tree.focus("0")
            self.select_module(self.mods[0])

    def _cancel_ui_on_disconnect(self) -> None:
        self._reset_scan_ui()
        self._pending_ident.clear()
        self._actions_busy = False
        self._clear_details()
        self._set_status("Няма връзка. Свържете се с адаптера, за да сканирате модулите.")

    def on_connection_lost(self) -> None:
        self._cancel_ui_on_disconnect()

    def on_connection_reset(self, connected: bool) -> None:
        """Нова връзка или прекъсване: изчиства списъка с модули."""
        if self.scanning:
            self.cancel_scan()
        self.mods = []
        self._pending_ident.clear()
        self._actions_busy = False
        self.selected = None
        self._reset_scan_ui()
        self._fill_list()
        self.progress.set(0)
        self._clear_details("—")
        if connected:
            self._set_status("Готово за сканиране. Натиснете „Сканирай модулите“.")
        else:
            self._set_status("Няма връзка. Свържете се с адаптера, за да сканирате модулите.")

    def on_hide(self) -> None:
        pass
