"""Главен прозорец на HondaDiag BG."""
from __future__ import annotations

import os
import queue
import sys
import threading
import time
from collections import deque
from tkinter import messagebox

import customtkinter as ctk

from .. import APP_NAME, __version__
from ..elm327 import list_serial_ports
from ..paths import resource_path
from ..service import Backend, DiagError
from . import theme as T
from .page_about import AboutPage
from .page_dashboard import DashboardPage
from .page_dtc import DtcPage
from .page_live import LivePage
from .page_modules import ModulesPage
from .page_report import ReportPage
from .widgets import ask_confirm

KIND_SIM_LABEL = "Демо симулатор (без кола)"
KIND_SERIAL_LABEL = "ELM327 USB / Bluetooth"
KIND_WIFI_LABEL = "ELM327 Wi-Fi"
KIND_BY_LABEL = {KIND_SIM_LABEL: "sim", KIND_SERIAL_LABEL: "serial", KIND_WIFI_LABEL: "wifi"}

PAGES = [
    ("dashboard", "Табло", "Преглед на автомобила, живи показатели и бързи действия"),
    ("live", "Живи данни", "Графика, таблица и запис в CSV — OBD-II или Honda PGM-FI"),
    ("dtc", "Грешки (DTC)", "OBD-II кодове, freeze frame, готовност на мониторите и изчистване"),
    ("modules", "Модули (Honda)", "Пълно сканиране на модулите по 29-битов CAN (UDS)"),
    ("report", "Отчет", "Генериране, преглед и запис на диагностичен отчет"),
    ("about", "Open source и помощ", "Готови безплатни решения, хардуер и ограничения"),
]


class HondaDiagApp(ctk.CTk):
    def __init__(self) -> None:
        ctk.set_appearance_mode("dark")
        super().__init__(fg_color=T.BG)
        self.title(f"{APP_NAME} {__version__} — диагностика на Honda")
        w, h = 1400, 900
        try:
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            w, h = min(w, sw - 60), min(h, sh - 90)
            x, y = max(0, (sw - w) // 2), max(0, (sh - h) // 2 - 10)
            self.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:  # noqa: BLE001
            self.geometry(f"{w}x{h}")
        self.minsize(1180, 760)
        try:
            icon = resource_path(os.path.join("assets", "icon.ico"))
            if os.path.exists(icon):
                self.iconbitmap(icon)
        except Exception:  # noqa: BLE001
            pass

        T.setup_ttk(self)

        self.backend = Backend()
        self.backend.log_cb = self._on_backend_log
        self.uiq: queue.Queue = queue.Queue()
        self.log_buf: deque[str] = deque(maxlen=600)
        self.at_buf: deque[str] = deque(maxlen=500)
        self._closing = False
        self._connecting = False
        self.conn_kind = "sim"
        self.current_page: str | None = None
        self.pages: dict = {}
        self.nav_buttons: dict = {}

        self._build_sidebar()
        self._build_main()
        self._build_pages()
        self.show_page("dashboard")
        self._update_conn_fields()
        self._update_chip()
        self.after(40, self._pump)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.log("Добре дошли в HondaDiag BG. За проба без автомобил изберете „Демо симулатор“ и натиснете „Свържи се“.")

    # ================================================================ изглед
    def _build_sidebar(self) -> None:
        side = ctk.CTkFrame(self, width=268, corner_radius=0, fg_color=T.SIDEBAR)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        brand = ctk.CTkFrame(side, fg_color="transparent")
        brand.pack(fill="x", padx=18, pady=(18, 4))
        row = ctk.CTkFrame(brand, fg_color="transparent")
        row.pack(anchor="w")
        ctk.CTkLabel(row, text="Honda", font=T.fnt(27, "bold"), text_color=T.TEXT).pack(side="left")
        ctk.CTkLabel(row, text="Diag", font=T.fnt(27, "bold"), text_color=T.ACCENT).pack(side="left")
        ctk.CTkLabel(row, text=" BG", font=T.fnt(15, "bold"), text_color=T.MUTED).pack(side="left", pady=(9, 0))
        ctk.CTkLabel(brand, text="Диагностика на Honda • OBD-II и Honda UDS", font=T.fnt(10), text_color=T.MUTED,
                     anchor="w").pack(anchor="w", pady=(2, 0))

        # карта за връзка
        conn = ctk.CTkFrame(side, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        conn.pack(fill="x", padx=12, pady=(12, 8))
        head = ctk.CTkFrame(conn, fg_color="transparent")
        head.pack(fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(head, text="ВРЪЗКА", font=T.fnt(9, "bold"), text_color=T.MUTED).pack(side="left")
        self.lbl_conn = ctk.CTkLabel(head, text="● Изключено", font=T.fnt(10, "bold"), text_color=T.MUTED)
        self.lbl_conn.pack(side="right")

        self.opt_kind = ctk.CTkOptionMenu(
            conn, values=[KIND_SIM_LABEL, KIND_SERIAL_LABEL, KIND_WIFI_LABEL], command=self._kind_changed,
            height=32, font=T.fnt(12), fg_color=T.CARD2, button_color=T.CARD3, button_hover_color=T.HOVER,
            dropdown_fg_color=T.CARD2, dropdown_hover_color=T.HOVER, dropdown_text_color=T.TEXT,
            text_color=T.TEXT, corner_radius=8, dynamic_resizing=False)
        self.opt_kind.set(KIND_SIM_LABEL)
        self.opt_kind.pack(fill="x", padx=12, pady=(0, 6))

        # ред за COM порт
        self.port_row = ctk.CTkFrame(conn, fg_color="transparent")
        self.opt_port = ctk.CTkOptionMenu(
            self.port_row, values=["—"], height=32, width=150, font=T.fnt(12), fg_color=T.CARD2,
            button_color=T.CARD3, button_hover_color=T.HOVER, dropdown_fg_color=T.CARD2,
            dropdown_hover_color=T.HOVER, dropdown_text_color=T.TEXT, text_color=T.TEXT, corner_radius=8,
            dynamic_resizing=False)
        self.opt_port.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(self.port_row, text="Обнови", width=64, height=32, command=self.refresh_ports, fg_color=T.CARD3,
                      hover_color=T.HOVER, text_color=T.TEXT, font=T.fnt(11), corner_radius=8).pack(side="left", padx=(6, 0))

        # ред за Wi-Fi
        self.wifi_row = ctk.CTkFrame(conn, fg_color="transparent")
        self.entry_host = ctk.CTkEntry(self.wifi_row, placeholder_text="192.168.0.10", height=32, width=140,
                                       font=T.fnt(12), fg_color=T.CARD2, border_color=T.BORDER, text_color=T.TEXT,
                                       placeholder_text_color=T.DIM)
        self.entry_host.pack(side="left", fill="x", expand=True)
        self.entry_port = ctk.CTkEntry(self.wifi_row, placeholder_text="35000", height=32, width=62, font=T.fnt(12),
                                       fg_color=T.CARD2, border_color=T.BORDER, text_color=T.TEXT,
                                       placeholder_text_color=T.DIM)
        self.entry_port.pack(side="left", padx=(6, 0))

        self.btn_conn = ctk.CTkButton(conn, text="Свържи се", command=self.toggle_connection, height=36,
                                      fg_color=T.ACCENT, hover_color=T.ACCENT_HOVER, text_color="#FFFFFF",
                                      font=T.fnt(13, "bold"), corner_radius=8)
        self.btn_conn.pack(fill="x", padx=12, pady=(2, 6))
        self.lbl_conn_hint = ctk.CTkLabel(conn, text="Демото работи без адаптер и без автомобил.", font=T.fnt(10),
                                          text_color=T.DIM, anchor="w", justify="left", wraplength=215)
        self.lbl_conn_hint.pack(fill="x", padx=12, pady=(0, 10))

        # навигация
        nav = ctk.CTkFrame(side, fg_color="transparent")
        nav.pack(fill="x", padx=10, pady=(6, 0))
        for key, title, _sub in PAGES:
            btn = ctk.CTkButton(nav, text=title, anchor="w", height=40, corner_radius=8, fg_color="transparent",
                                hover_color=T.CARD2, text_color=T.MUTED, font=T.fnt(13),
                                command=lambda k=key: self.show_page(k))
            btn.pack(fill="x", pady=1)
            self.nav_buttons[key] = btn

        # долен надпис
        foot = ctk.CTkLabel(side, text="© 2026 HondaDiag BG • GPL-3.0\nДанни: HondaDiagnosticSuite, python-OBD\nНе е свързано с Honda Motor Co.",
                            font=T.fnt(9), text_color=T.DIM, justify="left", anchor="w")
        foot.pack(side="bottom", fill="x", padx=18, pady=12)

    def _build_main(self) -> None:
        main = ctk.CTkFrame(self, fg_color=T.BG, corner_radius=0)
        main.pack(side="left", fill="both", expand=True)
        hdr = ctk.CTkFrame(main, fg_color="transparent", height=62)
        hdr.pack(fill="x", padx=22, pady=(14, 8))
        left = ctk.CTkFrame(hdr, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)
        self.lbl_page_title = ctk.CTkLabel(left, text="", font=T.fnt(23, "bold"), text_color=T.TEXT, anchor="w")
        self.lbl_page_title.pack(anchor="w")
        self.lbl_page_sub = ctk.CTkLabel(left, text="", font=T.fnt(11), text_color=T.MUTED, anchor="w")
        self.lbl_page_sub.pack(anchor="w")
        self.chip = ctk.CTkFrame(hdr, fg_color=T.CARD, corner_radius=15, border_width=1, border_color=T.BORDER)
        self.chip.pack(side="right", anchor="n", pady=(4, 0))
        self.lbl_chip = ctk.CTkLabel(self.chip, text="● Няма връзка", font=T.fnt(11, "bold"), text_color=T.MUTED)
        self.lbl_chip.pack(padx=14, pady=6)
        self.content = ctk.CTkFrame(main, fg_color="transparent")
        self.content.pack(fill="both", expand=True, padx=(22, 12), pady=(0, 14))

    def _build_pages(self) -> None:
        self.pages = {
            "dashboard": DashboardPage(self.content, self),
            "live": LivePage(self.content, self),
            "dtc": DtcPage(self.content, self),
            "modules": ModulesPage(self.content, self),
            "report": ReportPage(self.content, self),
            "about": AboutPage(self.content, self),
        }

    # ================================================================ страници
    def show_page(self, key: str) -> None:
        if key == self.current_page:
            return
        if self.current_page is not None:
            old = self.pages[self.current_page]
            try:
                old.on_hide()
            except Exception as exc:  # noqa: BLE001
                self.log(f"Грешка при скриване на страница: {exc}")
            old.pack_forget()
        self.current_page = key
        page = self.pages[key]
        page.pack(fill="both", expand=True)
        title, sub = next((t, s) for k, t, s in PAGES if k == key)
        self.lbl_page_title.configure(text=title)
        self.lbl_page_sub.configure(text=sub)
        for k, b in self.nav_buttons.items():
            if k == key:
                b.configure(fg_color=T.ACCENT_DARK, text_color="#FFFFFF", font=T.fnt(13, "bold"),
                            hover_color=T.ACCENT_DARK_HOVER)
            else:
                b.configure(fg_color="transparent", text_color=T.MUTED, font=T.fnt(13), hover_color=T.CARD2)
        try:
            page.on_show()
        except Exception as exc:  # noqa: BLE001
            self.log(f"Грешка при показване на страница: {exc}")

    # ================================================================ нишки
    def post(self, fn, *args) -> None:
        self.uiq.put((fn, args))

    def _pump(self) -> None:
        if self._closing:
            return
        try:
            for _ in range(400):
                fn, args = self.uiq.get_nowait()
                try:
                    fn(*args)
                except Exception as exc:  # noqa: BLE001
                    try:
                        self.log(f"Вътрешна грешка: {exc}")
                    except Exception:  # noqa: BLE001
                        pass
        except queue.Empty:
            pass
        try:
            self.after(30, self._pump)
        except Exception:  # noqa: BLE001
            pass

    def run_bg(self, fn, on_ok=None, on_err=None) -> None:
        def target() -> None:
            try:
                res = fn()
            except Exception as exc:  # noqa: BLE001
                if on_err is not None:
                    self.post(on_err, exc)
                else:
                    self.post(self.show_error, "Грешка", exc)
                return
            if on_ok is not None:
                self.post(on_ok, res)

        threading.Thread(target=target, daemon=True).start()

    def show_error(self, title: str, exc) -> None:
        self.log(f"{title}: {exc}")
        try:
            messagebox.showerror(title, str(exc), parent=self)
        except Exception:  # noqa: BLE001
            pass

    # ================================================================ лог
    def log(self, msg: str) -> None:
        """Запис в дневника (безопасно и от фонова нишка - минава през опашката)."""
        line = f"{time.strftime('%H:%M:%S')}  {msg}"
        if threading.current_thread() is threading.main_thread():
            self._deliver_log(line)
        else:
            self.post(self._deliver_log, line)

    def _on_backend_log(self, line: str) -> None:
        self.post(self._deliver_log, line)

    def _deliver_log(self, line: str) -> None:
        if "  AT " in line:
            self.at_buf.append(line)
            is_at = True
        else:
            self.log_buf.append(line)
            is_at = False
        dash = self.pages.get("dashboard")
        if dash is not None:
            dash.append_log_line(line, is_at)
        # файлов лог за поддръжка
        try:
            from ..paths import app_data_dir
            with open(app_data_dir() / "honda_diag.log", "a", encoding="utf-8") as fh:
                if not is_at:
                    fh.write(line + "\n")
        except Exception:  # noqa: BLE001
            pass

    # ================================================================ връзка
    def _kind_changed(self, value: str) -> None:
        self.conn_kind = KIND_BY_LABEL.get(value, "sim")
        self._update_conn_fields()

    def _update_conn_fields(self) -> None:
        for row in (self.port_row, self.wifi_row):
            row.pack_forget()
        hints = {
            "sim": "Демото работи без адаптер и без автомобил.",
            "serial": "Свържете ELM327 (USB или чифтосан Bluetooth) и изберете COM порта му.",
            "wifi": "ELM327 Wi-Fi: обикновено 192.168.0.10, порт 35000.",
        }
        self.lbl_conn_hint.configure(text=hints.get(self.conn_kind, ""))
        if self.conn_kind == "serial":
            self.port_row.pack(fill="x", padx=12, pady=(0, 6), before=self.btn_conn)
            if len(self.opt_port.cget("values")) <= 1:
                self.refresh_ports()
        elif self.conn_kind == "wifi":
            self.wifi_row.pack(fill="x", padx=12, pady=(0, 6), before=self.btn_conn)

    def refresh_ports(self) -> None:
        ports = list_serial_ports()
        values = ports if ports else ["Няма COM портове"]
        self.opt_port.configure(values=values)
        cur = self.opt_port.get()
        if cur not in ports:
            self.opt_port.set(values[0])
        self.log("Намерени COM портове: " + (", ".join(ports) if ports else "няма"))

    def _set_conn_status(self, text: str, color: str) -> None:
        self.lbl_conn.configure(text="● " + text, text_color=color)

    def _update_chip(self) -> None:
        b = self.backend
        if not b.connected:
            self.lbl_chip.configure(text="● Няма връзка", text_color=T.MUTED)
        elif b.kind == "sim":
            self.lbl_chip.configure(text="● Демо режим (симулатор)", text_color=T.WARN)
        elif b.kind == "wifi":
            self.lbl_chip.configure(text="● Свързано: ELM327 Wi-Fi", text_color=T.OK)
        else:
            self.lbl_chip.configure(text=f"● Свързано: {getattr(b, 'description', 'ELM327')}", text_color=T.OK)

    def require_connection(self) -> bool:
        if self.backend.connected:
            return True
        messagebox.showinfo("Няма връзка",
                            "Първо се свържете с адаптера (вляво, в секция „Връзка“).\n\n"
                            "За проба без автомобил изберете „Демо симулатор (без кола)“ и натиснете „Свържи се“.",
                            parent=self)
        return False

    def stop_all_pollers(self) -> None:
        try:
            self.pages["dashboard"].stop_polling()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.pages["live"].stop_now()
        except Exception:  # noqa: BLE001
            pass

    def toggle_connection(self) -> None:
        if self._connecting:
            return
        if self.backend.connected:
            self.disconnect()
        else:
            self.connect()

    def connect(self) -> None:
        kind = self.conn_kind
        args: dict = {}
        what = "демо симулатор"
        if kind == "serial":
            port = self.opt_port.get()
            if not port or port == "Няма COM портове":
                messagebox.showinfo("Няма COM порт",
                                    "Не е намерен сериен порт.\nВключете ELM327 адаптера (USB или чифтосан Bluetooth), "
                                    "натиснете „Обнови“ и изберете порта.", parent=self)
                return
            args = {"port": port}
            what = f"ELM327 на {port}"
        elif kind == "wifi":
            host = self.entry_host.get().strip() or "192.168.0.10"
            try:
                tcp = int(self.entry_port.get().strip() or "35000")
            except ValueError:
                messagebox.showerror("Грешен порт", "Портът трябва да е число (обикновено 35000).", parent=self)
                return
            args = {"host": host, "tcp_port": tcp}
            what = f"ELM327 Wi-Fi {host}:{tcp}"

        try:
            self.pages["modules"].cancel_scan()
        except Exception:  # noqa: BLE001
            pass
        self.stop_all_pollers()
        self._connecting = True
        self.btn_conn.configure(state="disabled", text="Свързване…")
        self._set_conn_status("Свързване…", T.WARN)
        self.log(f"Свързване: {what} …")

        def fn():
            self.backend.connect(kind, **args)
            return True

        self.run_bg(fn, on_ok=lambda _r: self._connected(), on_err=self._connect_failed)

    def _connected(self) -> None:
        self._connecting = False
        b = self.backend
        b.trace = bool(self.pages["dashboard"].var_trace.get())
        self.btn_conn.configure(state="normal", text="Прекъсни", fg_color=T.CARD2, hover_color=T.HOVER,
                                text_color=T.TEXT, border_width=1, border_color=T.BORDER)
        self._set_conn_status("Свързано", T.OK)
        self._update_chip()
        self.pages["live"].on_connection_changed(True)
        self.pages["modules"].on_connection_reset(True)
        self.pages["dtc"].render()
        self.pages["dashboard"].on_connected()
        if b.vin:
            self.log(f"Свързано с автомобила: VIN {b.vin}")
        self.log(f"Адаптер: {b.ident}; протокол: {b.protocol_text}; поддържани PID: {len(b.supported_pids)}")

    def _connect_failed(self, exc) -> None:
        self._connecting = False
        self.btn_conn.configure(state="normal", text="Свържи се", fg_color=T.ACCENT, hover_color=T.ACCENT_HOVER,
                                text_color="#FFFFFF", border_width=0)
        self._set_conn_status("Изключено", T.MUTED)
        self._update_chip()
        self.log(f"Неуспешна връзка: {exc}")
        messagebox.showerror("Неуспешна връзка", str(exc), parent=self)

    def disconnect(self) -> None:
        try:
            self.pages["modules"].cancel_scan()
        except Exception:  # noqa: BLE001
            pass
        self.stop_all_pollers()
        self.btn_conn.configure(state="disabled", text="Прекъсване…")

        def done(_res=None) -> None:
            self.btn_conn.configure(state="normal", text="Свържи се", fg_color=T.ACCENT, hover_color=T.ACCENT_HOVER,
                                    text_color="#FFFFFF", border_width=0)
            self._set_conn_status("Изключено", T.MUTED)
            self._update_chip()
            self.pages["live"].on_connection_changed(False)
            self.pages["modules"].on_connection_reset(False)
            self.pages["dashboard"].on_disconnected()
            self.pages["dtc"].render()
            if self.current_page == "report":
                self.pages["report"].refresh()

        def err(exc) -> None:
            self.log(f"Грешка при прекъсване: {exc}")
            done(None)

        self.run_bg(self.backend.disconnect, on_ok=done, on_err=err)

    # ================================================================ действия
    def do_read_obd_dtcs(self) -> None:
        if not self.require_connection():
            return
        if not self.backend.connected:
            return
        self.stop_all_pollers()
        dash = self.pages["dashboard"]
        dash.btn_read.configure(state="disabled")
        dash.set_action_status("Четене на OBD-II кодове, freeze frame и готовност…")
        b = self.backend

        def fn():
            res = b.read_dtcs_obd()
            res["freeze"] = b.read_freeze_frame()
            b.read_this_cycle_status()
            return res

        def ok(res) -> None:
            dash.btn_read.configure(state="normal")
            self.pages["dtc"].render()
            dash.refresh_all()
            n = sum(len(res.get(k, [])) for k in ("stored", "pending", "permanent"))
            mil = "Check Engine свети" if res["stored"] else "Check Engine не свети"
            dash.set_action_status(
                f"Готово: {n} кода (запомнени {len(res['stored'])}, чакащи {len(res['pending'])}, постоянни "
                f"{len(res['permanent'])}); {mil}. Подробности — в „Грешки (DTC)“.", T.OK)

        def err(exc) -> None:
            dash.btn_read.configure(state="normal")
            dash.set_action_status(f"Грешка: {str(exc)[:90]}", T.DANGER)
            self.show_error("Грешка при четене на OBD-II кодове", exc)

        self.run_bg(fn, on_ok=ok, on_err=err)

    def do_clear_obd(self) -> None:
        if not self.require_connection():
            return
        if not ask_confirm(
            self, "Изчистване на OBD кодове",
            "Да се изчистят ли всички запомнени и чакащи OBD-II кодове?\n\n"
            "Ще бъдат изтрити и freeze frame данните, а готовността на мониторите ще се нулира. Постоянните кодове "
            "(Mode 0A) се изтриват от ECU едва след като неизправността бъде отстранена и автомобилът мине няколко "
            "цикъла на шофиране.\n\nНе изчиствайте кодовете, преди да сте отстранили причината!",
            yes="Изчисти кодовете", no="Отказ"):
            return
        self.clear_obd_dtcs()

    def clear_obd_dtcs(self, after=None) -> None:
        if not self.backend.connected:
            return
        self.stop_all_pollers()
        dash = self.pages["dashboard"]
        dash.btn_clear.configure(state="disabled")
        dash.set_action_status("Изчистване на OBD кодове…")
        b = self.backend

        def fn():
            b.clear_dtcs_obd()
            time.sleep(0.4)
            try:
                b.read_status()
            except DiagError:
                pass
            return True

        def ok(_res) -> None:
            dash.btn_clear.configure(state="normal")
            dash.refresh_all()
            self.pages["dtc"].render()
            dash.set_action_status("OBD кодовете са изчистени. Freeze frame и готовността на мониторите са нулирани.", T.OK)
            if after is not None:
                after()

        def err(exc) -> None:
            dash.btn_clear.configure(state="normal")
            dash.set_action_status(f"Грешка: {str(exc)[:90]}", T.DANGER)
            self.show_error("Грешка при изчистване на кодове", exc)

        self.run_bg(fn, on_ok=ok, on_err=err)

    # ================================================================ затваряне
    def _on_close(self) -> None:
        if self._closing:
            return
        self._closing = True
        try:
            self.pages["modules"].cancel_scan()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.pages["live"].stop_now()
            self.pages["dashboard"].stop_polling()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.backend.trace = False
            self.backend.disconnect(quiet=True)
        except Exception:  # noqa: BLE001
            pass
        self.destroy()


def main() -> None:
    app = HondaDiagApp()
    app.mainloop()


if __name__ == "__main__":
    main()
