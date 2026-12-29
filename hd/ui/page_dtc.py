"""Страница „Грешки (DTC)“: OBD-II кодове, freeze frame и готовност на мониторите."""
from __future__ import annotations

import time

import customtkinter as ctk

from .. import obd_pids
from ..dtc_lookup import lookup_dtc
from . import theme as T
from .widgets import StatCard, ask_confirm, make_tree

_KIND_LABEL = {"stored": "Запомнен", "pending": "Чакащ", "permanent": "Постоянен"}


class DtcPage(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self._busy = False
        self._rows: list[dict] = []
        self._build()

    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # лента с действия
        bar = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.btn_read = T.primary_btn(bar, "Прочети OBD кодове", self._read, width=180)
        self.btn_read.pack(side="left", padx=(12, 8), pady=10)
        self.btn_ff = T.secondary_btn(bar, "Freeze frame", self._read_freeze, width=130)
        self.btn_ff.pack(side="left", padx=(0, 8), pady=10)
        self.btn_ready = T.secondary_btn(bar, "Готовност", self._read_readiness, width=120)
        self.btn_ready.pack(side="left", padx=(0, 8), pady=10)
        self.btn_clear = T.danger_btn(bar, "Изчисти OBD кодове…", self._clear, width=180)
        self.btn_clear.pack(side="left", padx=(0, 8), pady=10)
        self.lbl_status = ctk.CTkLabel(bar, text="Няма прочетени данни.", font=T.fnt(11), text_color=T.MUTED)
        self.lbl_status.pack(side="right", padx=14)

        # обобщение
        summary = ctk.CTkFrame(self, fg_color="transparent")
        summary.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        for i in range(4):
            summary.grid_columnconfigure(i, weight=1, uniform="sum")
        self.card_mil = StatCard(summary, "Check Engine (MIL)", "—", "Няма данни", value_size=19)
        self.card_stored = StatCard(summary, "Запомнени кодове", "—", "Mode 03", value_size=24)
        self.card_pending = StatCard(summary, "Чакащи кодове", "—", "Mode 07", value_size=24)
        self.card_perm = StatCard(summary, "Постоянни кодове", "—", "Mode 0A", value_size=24)
        for i, c in enumerate((self.card_mil, self.card_stored, self.card_pending, self.card_perm)):
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6))

        # основно съдържание
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=2, column=0, sticky="nsew")
        main.grid_rowconfigure(0, weight=1)
        main.grid_columnconfigure(0, weight=3)
        main.grid_columnconfigure(1, weight=2)

        left = ctk.CTkFrame(main, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.grid_rowconfigure(1, weight=1)
        left.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(left, text="КОДОВЕ ОТ ECU (OBD-II)", font=T.fnt(10, "bold"), text_color=T.MUTED, anchor="w").grid(
            row=0, column=0, sticky="ew", padx=14, pady=(12, 4))
        f1, self.tree = make_tree(left, [
            ("code", "Код", 62, "w", False),
            ("kind", "Тип", 88, "w", False),
            ("desc", "Описание", 240, "w", True),
            ("src", "Източник", 74, "center", False),
        ], height=12, hscroll=True)
        f1.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 4))
        self.tree.tag_configure("stored", foreground="#FF7B7F")
        self.tree.tag_configure("pending", foreground=T.WARN)
        self.tree.tag_configure("permanent", foreground=T.PURPLE)
        self.tree.tag_configure("muted", foreground=T.MUTED)
        self.tree.bind("<<TreeviewSelect>>", self._on_dtc_select)
        self.lbl_detail = ctk.CTkLabel(left, text="", font=T.fnt(11), text_color="#C9D0DC", anchor="w",
                                       justify="left", wraplength=580)
        self.lbl_detail.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 10))

        right = ctk.CTkFrame(main, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)
        right.grid_columnconfigure(0, weight=1)

        ff_card = ctk.CTkFrame(right, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        ff_card.grid(row=0, column=0, sticky="nsew", pady=(0, 10))
        ff_card.grid_rowconfigure(2, weight=1)
        ff_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(ff_card, text="FREEZE FRAME", font=T.fnt(10, "bold"), text_color=T.MUTED, anchor="w").grid(
            row=0, column=0, sticky="ew", padx=14, pady=(12, 0))
        self.lbl_ff = ctk.CTkLabel(ff_card, text="Няма данни. Натиснете „Freeze frame“.", font=T.fnt(11),
                                   text_color=T.MUTED, anchor="w")
        self.lbl_ff.grid(row=1, column=0, sticky="ew", padx=14, pady=(2, 4))
        f2, self.ff_tree = make_tree(ff_card, [
            ("name", "Параметър", 190, "w", True),
            ("value", "Стойност", 76, "e", False),
            ("unit", "Единица", 58, "w", False),
        ], height=6, hscroll=True)
        f2.grid(row=2, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self.ff_tree.tag_configure("muted", foreground=T.MUTED)

        mon_card = ctk.CTkFrame(right, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        mon_card.grid(row=1, column=0, sticky="nsew")
        mon_card.grid_rowconfigure(2, weight=1)
        mon_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(mon_card, text="ГОТОВНОСТ НА МОНИТОРИТЕ", font=T.fnt(10, "bold"), text_color=T.MUTED,
                     anchor="w").grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 0))
        self.lbl_mon = ctk.CTkLabel(mon_card, text="Няма данни. Натиснете „Готовност“.", font=T.fnt(11),
                                    text_color=T.MUTED, anchor="w", justify="left", wraplength=380)
        self.lbl_mon.grid(row=1, column=0, sticky="ew", padx=14, pady=(2, 4))
        f3, self.mon_tree = make_tree(mon_card, [
            ("name", "Монитор", 180, "w", True),
            ("kind", "Вид", 86, "w", False),
            ("state", "Състояние", 94, "w", False),
        ], height=7, hscroll=True)
        f3.grid(row=2, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self.mon_tree.tag_configure("ok", foreground=T.OK)
        self.mon_tree.tag_configure("bad", foreground=T.WARN)
        self.mon_tree.tag_configure("muted", foreground=T.MUTED)

        self.lbl_note = ctk.CTkLabel(
            self, text="Кодовете на ABS/VSA, SRS (възглавници), EPS (волан), таблото и другите модули се четат и изчистват "
                       "от страница „Модули (Honda)“. Тук са само стандартните OBD-II кодове на двигателя/трансмисията.",
            font=T.fnt(11), text_color=T.DIM, anchor="w", justify="left", wraplength=1200)
        self.lbl_note.grid(row=3, column=0, sticky="ew", pady=(8, 0))

    # ------------------------------------------------------------- рендиране
    def _set_status(self, text: str, color: str | None = None) -> None:
        self.lbl_status.configure(text=text, text_color=color or T.MUTED)

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        for b in (self.btn_read, self.btn_ff, self.btn_ready, self.btn_clear):
            b.configure(state=state)
        if text:
            self._set_status(text)

    def _on_dtc_select(self, _event=None) -> None:
        sel = self.tree.selection()
        if not sel:
            self.lbl_detail.configure(text="")
            return
        for r in self._rows:
            if r["iid"] == sel[0]:
                src = f"  [{r['src']}]" if r["src"] else ""
                self.lbl_detail.configure(text=f"{r['code']} ({r['kind']}): {r['desc']}{src}")
                return
        self.lbl_detail.configure(text="")

    def render(self) -> None:
        b = self.app.backend
        # таблица с кодове
        self.tree.delete(*self.tree.get_children())
        self._rows = []
        dtcs = b.obd_dtcs or {}
        n = 0
        for kind in ("stored", "pending", "permanent"):
            for code in dtcs.get(kind, []):
                desc, src = lookup_dtc(code)
                iid = f"r{n}"
                self.tree.insert("", "end", iid=iid, values=(code, _KIND_LABEL[kind], desc or "Няма описание в базата.",
                                                             src or ""), tags=(kind,))
                self._rows.append({"iid": iid, "code": code, "kind": _KIND_LABEL[kind],
                                   "desc": desc or "Няма описание в базата.", "src": src or ""})
                n += 1
        if n == 0:
            hint = "Няма записани кодове." if b.connected else "Няма връзка."
            self.tree.insert("", "end", iid="msg", values=("—", "", hint, ""), tags=("muted",))
            self.lbl_detail.configure(text="")
        else:
            self.tree.selection_set("r0")
            self._on_dtc_select()
        self.card_stored.set(str(len(dtcs.get("stored", []))) if b.connected else "—")
        self.card_pending.set(str(len(dtcs.get("pending", []))) if b.connected else "—")
        self.card_perm.set(str(len(dtcs.get("permanent", []))) if b.connected else "—")
        mon = b.monitor
        if mon:
            self.card_mil.set("ВКЛЮЧЕНА" if mon["mil"] else "изключена",
                              f"Кодове в ECU: {mon['dtc_count']} • {mon['ignition']}",
                              T.DANGER if mon["mil"] else T.OK, T.DANGER if mon["mil"] else T.OK)
        else:
            self.card_mil.set("—", "Няма данни", value_color=T.TEXT)
        self._render_freeze()
        self._render_monitors()

    def _render_freeze(self) -> None:
        b = self.app.backend
        self.ff_tree.delete(*self.ff_tree.get_children())
        ff = b.freeze
        if not ff:
            self.lbl_ff.configure(text="Няма записан freeze frame." if b.connected else "Няма връзка.")
            self.ff_tree.insert("", "end", values=("—", "", ""), tags=("muted",))
            return
        self.lbl_ff.configure(text=f"Код, причинил записа: {ff['dtc']}")
        for _pid, name, val, unit in ff["values"]:
            self.ff_tree.insert("", "end", values=(name, obd_pids.format_value(val, unit), unit))

    def _render_monitors(self) -> None:
        b = self.app.backend
        self.mon_tree.delete(*self.mon_tree.get_children())
        mon = b.monitor
        if not mon:
            self.lbl_mon.configure(text="Няма данни за мониторите." if b.connected else "Няма връзка.")
            self.mon_tree.insert("", "end", values=("—", "", ""), tags=("muted",))
            return
        parts = ["MIL: ВКЛЮЧЕНА" if mon["mil"] else "MIL: изключена", f"кодове: {mon['dtc_count']}", mon["ignition"]]
        self.lbl_mon.configure(text=" • ".join(parts))
        for c in mon["continuous"]:
            self.mon_tree.insert("", "end", values=(c["name"], "непрекъснат",
                                                    "НЕЗАВЪРШЕН" if c["incomplete"] else "завършен"),
                                 tags=("bad" if c["incomplete"] else "ok",))
        for c in mon["noncontinuous"]:
            self.mon_tree.insert("", "end", values=(c["name"], "прекъснат",
                                                    "НЕЗАВЪРШЕН" if c["incomplete"] else "завършен"),
                                 tags=("bad" if c["incomplete"] else "ok",))
        tc = (b.readiness or {}).get("this_cycle")
        if tc:
            self.mon_tree.insert("", "end", values=("— Този цикъл на шофиране —", "", ""), tags=("muted",))
            for c in tc["continuous"] + tc["noncontinuous"]:
                self.mon_tree.insert("", "end", values=(c["name"], "този цикъл",
                                                        "НЕЗАВЪРШЕН" if c["incomplete"] else "завършен"),
                                     tags=("bad" if c["incomplete"] else "ok",))

    # ------------------------------------------------------------- действия
    def _run(self, fn, on_ok, status: str) -> None:
        if not self.app.require_connection():
            return
        if self._busy:
            return
        self.app.stop_all_pollers()
        self._set_busy(True, status)

        def ok(res):
            self._set_busy(False)
            on_ok(res)
            self._set_status("Готово в " + time.strftime("%H:%M:%S"), T.OK)

        def err(exc):
            self._set_busy(False)
            self._set_status(f"Грешка: {str(exc)[:80]}", T.DANGER)
            self.app.show_error("Грешка при диагностика", exc)

        self.app.run_bg(fn, on_ok=ok, on_err=err)

    def _read(self) -> None:
        b = self.app.backend

        def fn():
            res = b.read_dtcs_obd()
            res["freeze"] = b.read_freeze_frame()
            return res

        def ok(_res):
            self.render()
            self.app.pages["dashboard"].refresh_status_cards()

        self._run(fn, ok, "Четене на OBD-II кодове…")

    def _read_freeze(self) -> None:
        b = self.app.backend

        def ok(_res):
            self._render_freeze()

        self._run(b.read_freeze_frame, ok, "Четене на freeze frame…")

    def _read_readiness(self) -> None:
        b = self.app.backend

        def ok(_res):
            self.render()
            self.app.pages["dashboard"].refresh_status_cards()

        self._run(b.read_readiness, ok, "Четене на готовността…")

    def _clear(self) -> None:
        if not self.app.require_connection() or self._busy:
            return
        if not ask_confirm(
            self, "Изчистване на OBD кодове",
            "Да се изчистят ли всички запомнени и чакащи OBD-II кодове?\n\n"
            "Ще бъдат изтрити и freeze frame данните, а готовността на мониторите ще се нулира. "
            "Постоянните кодове (Mode 0A) се изтриват от ECU едва след като неизправността бъде отстранена и "
            "автомобилът мине няколко цикъла на шофиране.\n\n"
            "Не изчиствайте кодовете, преди да сте отстранили причината!",
            yes="Изчисти кодовете", no="Отказ"):
            return
        self.app.clear_obd_dtcs(after=self._after_clear)

    def _after_clear(self) -> None:
        self.render()
        self.app.pages["dashboard"].refresh_status_cards()
        self._set_status("OBD кодовете са изчистени (" + time.strftime("%H:%M:%S") + ")", T.OK)

    def on_show(self) -> None:
        if not self._busy:
            self.render()
        if not self.app.backend.connected:
            self._set_status("Няма връзка.")
