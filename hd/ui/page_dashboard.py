"""Страница „Табло“: обобщение, датчици и бързи действия."""
from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from .. import obd_pids
from . import theme as T
from .widgets import Gauge, StatCard


class DashboardPage(ctk.CTkScrollableFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent", scrollbar_button_color=T.CARD3,
                         scrollbar_button_hover_color="#3A4252")
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self._worker = None
        self._errors = 0
        self._view = "log"
        self._build()

    # ------------------------------------------------------------- изграждане
    def _build(self) -> None:
        # 1) карти със състоянието
        stats = ctk.CTkFrame(self, fg_color="transparent")
        stats.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        for i in range(4):
            stats.grid_columnconfigure(i, weight=1, uniform="stats")
        self.card_vehicle = StatCard(stats, "Автомобил", "—", "Свържете се, за да прочетем VIN и данни от ECU.",
                                     value_size=17, wraplength=212)
        self.card_conn = StatCard(stats, "Връзка", "Изключена", "Изберете адаптер вляво и натиснете „Свържи се“.",
                                  value_size=17, wraplength=212)
        self.card_engine = StatCard(stats, "Двигател (OBD-II)", "—", "Няма данни за Check Engine и кодовете.",
                                    wraplength=212)
        self.card_ready = StatCard(stats, "Готовност на мониторите", "—", "Няма данни.", wraplength=212)
        for i, c in enumerate((self.card_vehicle, self.card_conn, self.card_engine, self.card_ready)):
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6))

        # 2) живи показатели
        gauge_card = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        gauge_card.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        gauge_card.grid_columnconfigure(0, weight=1)
        top = ctk.CTkFrame(gauge_card, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 0))
        ctk.CTkLabel(top, text="ЖИВИ ПОКАЗАТЕЛИ", font=T.fnt(10, "bold"), text_color=T.MUTED).pack(side="left")
        self.lbl_poll = ctk.CTkLabel(top, text="● изчаква връзка", font=T.fnt(11), text_color=T.DIM)
        self.lbl_poll.pack(side="right")
        body = ctk.CTkFrame(gauge_card, fg_color="transparent")
        body.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 8))
        for i in range(4):
            body.grid_columnconfigure(i, weight=1, uniform="gauge")
        self.g_rpm = Gauge(body, "ОБОРОТИ", "об/мин", 0, 7000, ticks=7, decimals=0, warn_above=6200)
        self.g_speed = Gauge(body, "СКОРОСТ", "км/ч", 0, 200, ticks=8, decimals=0, color=T.BLUE)
        self.g_ect = Gauge(body, "ОХЛАЖДАЩА ТЕЧНОСТ", "°C", 40, 130, ticks=6, decimals=0, color=T.OK, warn_above=112)
        self.g_rpm.grid(row=0, column=0, pady=4)
        self.g_speed.grid(row=0, column=1, pady=4)
        self.g_ect.grid(row=0, column=2, pady=4)
        mini = ctk.CTkFrame(body, fg_color=T.CARD2, corner_radius=10)
        mini.grid(row=0, column=3, sticky="nsew", padx=(8, 8), pady=14)
        mini.grid_columnconfigure(1, weight=1)
        self.lbl_volt = self._mini_stat(mini, 0, "НАПРЕЖЕНИЕ, V", T.BLUE)
        self.lbl_tps = self._mini_stat(mini, 1, "ДРОСЕЛ, %", T.PURPLE)
        ctk.CTkLabel(mini, text="Стойностите се обновяват\nавтоматично, докато тази\nстраница е отворена.",
                     font=T.fnt(10), text_color=T.DIM, justify="left").grid(row=4, column=0, columnspan=2, sticky="w",
                                                                          padx=14, pady=(8, 12))

        # 3) бързи действия
        act = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        act.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        act.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(act, text="БЪРЗИ ДЕЙСТВИЯ", font=T.fnt(10, "bold"), text_color=T.MUTED).grid(
            row=0, column=0, sticky="w", padx=16, pady=(12, 6))
        row = ctk.CTkFrame(act, fg_color="transparent")
        row.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))
        self.btn_read = T.primary_btn(row, "Прочети OBD кодове", self.app.do_read_obd_dtcs, width=190)
        self.btn_read.pack(side="left", padx=(0, 8))
        self.btn_scan = T.secondary_btn(row, "Пълно сканиране на модулите", self._scan, width=230)
        self.btn_scan.pack(side="left", padx=(0, 8))
        self.btn_clear = T.danger_btn(row, "Изчисти OBD кодове…", self.app.do_clear_obd, width=190)
        self.btn_clear.pack(side="left", padx=(0, 8))
        self.lbl_action = ctk.CTkLabel(act, text="", font=T.fnt(11), text_color=T.MUTED, anchor="w")
        self.lbl_action.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 12))

        # 4) дневник
        log_card = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        log_card.grid(row=3, column=0, sticky="ew")
        log_card.grid_columnconfigure(0, weight=1)
        ltop = ctk.CTkFrame(log_card, fg_color="transparent")
        ltop.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))
        ctk.CTkLabel(ltop, text="ДНЕВНИК", font=T.fnt(10, "bold"), text_color=T.MUTED).pack(side="left")
        self.seg_view = ctk.CTkSegmentedButton(
            ltop, values=["Дневник", "AT комуникация"], command=self._switch_view,
            font=T.fnt(11), height=28, fg_color=T.CARD2, selected_color=T.ACCENT,
            selected_hover_color=T.ACCENT_HOVER, unselected_color=T.CARD2, unselected_hover_color=T.HOVER,
            text_color=T.TEXT,
        )
        self.seg_view.set("Дневник")
        self.seg_view.pack(side="left", padx=(14, 0))
        self.var_trace = tk.BooleanVar(value=False)
        self.sw_trace = ctk.CTkSwitch(ltop, text="Запис на AT комуникацията", variable=self.var_trace,
                                      command=self._toggle_trace, font=T.fnt(11), text_color=T.MUTED,
                                      progress_color=T.ACCENT, button_color=T.TEXT, button_hover_color=T.TEXT,
                                      width=44, switch_width=38, switch_height=18)
        self.sw_trace.pack(side="right")
        self.txt_log = ctk.CTkTextbox(log_card, height=170, fg_color="#12151B", text_color="#C9D0DC",
                                      font=ctk.CTkFont(family=T.MONO, size=11), wrap="word", corner_radius=8,
                                      border_width=1, border_color=T.BORDER, activate_scrollbars=True)
        self.txt_log.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 12))
        self.txt_log.configure(state="disabled")
        self._refill_log()

    def _mini_stat(self, parent, index: int, title: str, color: str) -> ctk.CTkLabel:
        ctk.CTkLabel(parent, text=title, font=T.fnt(9, "bold"), text_color=T.MUTED).grid(
            row=index * 2, column=0, columnspan=2, sticky="w", padx=14, pady=(12 if index == 0 else 8, 0))
        val = ctk.CTkLabel(parent, text="—", font=T.fnt(24, "bold"), text_color=color)
        val.grid(row=index * 2 + 1, column=0, columnspan=2, sticky="w", padx=14)
        return val

    # ------------------------------------------------------------------- лог
    def append_log_line(self, line: str, is_at: bool) -> None:
        if (self._view == "at") != is_at:
            return
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", line + "\n")
        try:
            self.txt_log.see("end")
        except Exception:  # noqa: BLE001
            pass
        self.txt_log.configure(state="disabled")

    def _refill_log(self) -> None:
        self.txt_log.configure(state="normal")
        self.txt_log.delete("1.0", "end")
        buf = self.app.at_buf if self._view == "at" else self.app.log_buf
        if buf:
            self.txt_log.insert("end", "\n".join(buf) + "\n")
        elif self._view == "at":
            self.txt_log.insert("end", "AT комуникацията не се записва. Включете превключвателя „Запис на AT комуникацията“.\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _switch_view(self, value: str) -> None:
        self._view = "at" if value.startswith("AT") else "log"
        self._refill_log()

    def _toggle_trace(self) -> None:
        on = bool(self.var_trace.get())
        self.app.backend.trace = on
        if on and self._view != "at":
            self.seg_view.set("AT комуникация")
            self._view = "at"
        self._refill_log()
        self.app.log("Записът на AT комуникацията е " + ("включен." if on else "изключен."))

    # ------------------------------------------------------------ състояние
    def set_action_status(self, text: str, color: str | None = None) -> None:
        self.lbl_action.configure(text=text, text_color=color or T.MUTED)

    def refresh_all(self) -> None:
        b = self.app.backend
        if b.connected:
            # карта автомобил
            if b.vin:
                info = b.vin_info or {}
                parts = [p for p in (info.get("make"), info.get("year"), info.get("region")) if p]
                self.card_vehicle.set(b.vin, " • ".join(parts) if parts else "VIN прочетен")
            else:
                self.card_vehicle.set("—", "VIN не е наличен (поддържа се от по-нови автомобили).")
            # карта връзка
            volt = f" • {b.adapter_voltage:.1f} V" if b.adapter_voltage else ""
            self.card_conn.set("Свързана", f"{b.description}\n{b.protocol_text}{volt}", T.OK)
            self.refresh_status_cards()
        else:
            self.card_vehicle.set("—", "Свържете се, за да прочетем VIN и данни от ECU.")
            self.card_conn.set("Изключена", "Изберете адаптер вляво и натиснете „Свържи се“.", T.MUTED, T.TEXT)
            self.card_engine.set("—", "Няма данни за Check Engine и кодовете.", value_color=T.TEXT)
            self.card_ready.set("—", "Няма данни.", value_color=T.TEXT)
            for g in (self.g_rpm, self.g_speed, self.g_ect):
                g.set_value(None)
            self.lbl_volt.configure(text="—")
            self.lbl_tps.configure(text="—")
            self.lbl_poll.configure(text="● изчаква връзка", text_color=T.DIM)

    def refresh_status_cards(self) -> None:
        b = self.app.backend
        mon = b.monitor
        if not mon:
            self.card_engine.set("—", "Натиснете „Прочети OBD кодове“ за състоянието на двигателя.", value_color=T.TEXT)
            self.card_ready.set("—", "Няма данни.")
            return
        if mon["mil"]:
            self.card_engine.set("MIL ВКЛЮЧЕНА", f"Check Engine свети • кодове в ECU: {mon['dtc_count']}", T.DANGER, T.DANGER)
        else:
            self.card_engine.set("MIL изключена", f"Check Engine не свети • кодове в ECU: {mon['dtc_count']}", T.OK, T.TEXT)
        monitors = mon["continuous"] + mon["noncontinuous"]
        total = len(monitors)
        incomplete = [m["name"] for m in monitors if m["incomplete"]]
        if total:
            if incomplete:
                self.card_ready.set(f"{total - len(incomplete)}/{total} готови",
                                    "Незавършени: " + ", ".join(incomplete), T.WARN)
            else:
                self.card_ready.set(f"{total}/{total} готови", "Всички поддържани монитори са завършени.", T.OK)

    # ------------------------------------------------------------ автоматично
    def _poll_tasks(self):
        b = self.app.backend
        tasks = []
        if 0x0C in b.supported_pids:
            tasks.append(("rpm", lambda: b.read_pid(0x0C, 1.0)))
        if 0x0D in b.supported_pids:
            tasks.append(("speed", lambda: b.read_pid(0x0D, 1.0)))
        if 0x05 in b.supported_pids:
            tasks.append(("ect", lambda: b.read_pid(0x05, 1.0)))
        if 0x11 in b.supported_pids:
            tasks.append(("tps", lambda: b.read_pid(0x11, 1.0)))
        if 0x42 in b.supported_pids:
            tasks.append(("volt", lambda: b.read_pid(0x42, 1.0)))
        return tasks

    def start_polling(self) -> None:
        self.stop_polling()
        if not self.app.backend.connected:
            return
        from ..worker import PollWorker
        tasks = self._poll_tasks()
        if not tasks:
            self.lbl_poll.configure(text="● няма поддържани PID", text_color=T.WARN)
            return
        self._errors = 0
        self._worker = PollWorker(
            tasks,
            on_sample=lambda ts, key, val: self.app.post(self._on_sample, key, val),
            on_error=lambda key, exc: self.app.post(self._on_error, key, exc),
            gap=0.03, period=0.35, name="dashboard-poll",
        )
        self._worker.start()
        self.lbl_poll.configure(text="● четене…", text_color=T.OK)

    def stop_polling(self) -> None:
        w = self._worker
        self._worker = None
        if w is not None:
            w.stop()

    def on_show(self) -> None:
        self.refresh_all()
        self._refill_log()
        if self.app.backend.trace:
            self.sw_trace.select()
        else:
            self.sw_trace.deselect()
        if self.app.backend.connected:
            self.start_polling()

    def on_hide(self) -> None:
        self.stop_polling()

    def on_connected(self) -> None:
        self.refresh_all()
        self.start_polling()

    def on_disconnected(self) -> None:
        self.stop_polling()
        self.refresh_all()

    def _on_sample(self, key: str, val) -> None:
        if key == "rpm":
            self.g_rpm.set_value(val)
        elif key == "speed":
            self.g_speed.set_value(val)
        elif key == "ect":
            self.g_ect.set_value(val)
        elif key == "tps":
            self.lbl_tps.configure(text=obd_pids.format_value(val))
        elif key == "volt":
            self.lbl_volt.configure(text=obd_pids.format_value(val))
        if self._errors:
            self._errors = 0

    def _on_error(self, key: str, exc: Exception) -> None:
        self._errors += 1
        if self._errors >= 2:
            self.stop_polling()
            self.lbl_poll.configure(text="● няма връзка с автомобила", text_color=T.DANGER)
            self.app.log(f"Автоматичното четене спря: {exc}")

    # ---------------------------------------------------------------- действия
    def _scan(self) -> None:
        if not self.app.require_connection():
            return
        self.stop_polling()
        self.app.show_page("modules")
        self.app.pages["modules"].start_scan()
