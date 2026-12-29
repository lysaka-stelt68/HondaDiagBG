"""Страница „Живи данни“: таблица, графика и запис в CSV (OBD-II или Honda PGM-FI)."""
from __future__ import annotations

import csv
import time
import tkinter as tk
from collections import deque
from tkinter import messagebox

import customtkinter as ctk

from .. import obd_pids, pgfi
from ..paths import logs_dir
from ..worker import PollWorker
from . import theme as T
from .widgets import TimeChart, make_tree

SRC_OBD = "obd"
SRC_HONDA = "honda"
SEG_VALUES = ["OBD-II (стандартни)", "Honda PGM-FI (разширени)"]


class LivePage(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.source = SRC_OBD
        self.active: dict[str, set[str]] = {SRC_OBD: set(), SRC_HONDA: set()}
        self.chart_keys: dict[str, list[str]] = {SRC_OBD: [], SRC_HONDA: []}
        self.data: dict[str, tuple[object, float]] = {}
        self.series: dict[str, deque] = {}
        self._dirty = False
        self.worker: PollWorker | None = None
        self._gen = 0
        self._tick_job = None
        self._rec: dict | None = None
        self._checks: dict[str, ctk.CTkCheckBox] = {}
        self._build()

    # ------------------------------------------------------------- изграждане
    def _build(self) -> None:
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # лента с инструменти
        bar = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.seg_source = ctk.CTkSegmentedButton(
            bar, values=SEG_VALUES, command=self._source_changed, font=T.fnt(12, "bold"), height=34,
            fg_color=T.CARD2, selected_color=T.ACCENT, selected_hover_color=T.ACCENT_HOVER,
            unselected_color=T.CARD2, unselected_hover_color=T.HOVER, text_color=T.TEXT)
        self.seg_source.set(SEG_VALUES[0])
        self.seg_source.pack(side="left", padx=(12, 14), pady=10)
        self.btn_run = T.primary_btn(bar, "Старт", self._toggle_run, width=110)
        self.btn_run.pack(side="left", padx=(0, 8), pady=10)
        self.btn_rec = T.secondary_btn(bar, "● Запис CSV", self._toggle_record, width=150)
        self.btn_rec.pack(side="left", padx=(0, 8), pady=10)
        self.btn_clear = T.secondary_btn(bar, "Изчисти графиката", self._clear_chart, width=150)
        self.btn_clear.pack(side="left", padx=(0, 8), pady=10)
        self.lbl_status = ctk.CTkLabel(bar, text="Свържете се, за да четете живи данни.", font=T.fnt(11),
                                       text_color=T.MUTED, anchor="e")
        self.lbl_status.pack(side="right", padx=14)

        # съдържание
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew")
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)

        # ляв панел: избор на параметри
        left = ctk.CTkFrame(body, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER, width=330)
        left.grid(row=0, column=0, sticky="nsw", padx=(0, 10))
        left.grid_propagate(False)
        left.grid_rowconfigure(3, weight=1)
        left.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(left, text="ПАРАМЕТРИ", font=T.fnt(10, "bold"), text_color=T.MUTED, anchor="w").grid(
            row=0, column=0, sticky="ew", padx=14, pady=(12, 4))
        self.entry_search = ctk.CTkEntry(left, placeholder_text="Търсене на параметър…", height=32,
                                         fg_color=T.CARD2, border_color=T.BORDER, text_color=T.TEXT,
                                         placeholder_text_color=T.DIM, font=T.fnt(12))
        self.entry_search.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 4))
        self.entry_search.bind("<KeyRelease>", lambda _e: self._rebuild_list())
        mini = ctk.CTkFrame(left, fg_color="transparent")
        mini.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 2))
        ctk.CTkButton(mini, text="Избери всички", command=lambda: self._select_all(True), fg_color="transparent",
                      hover_color=T.CARD2, text_color=T.BLUE, font=T.fnt(11), height=24, width=100).pack(side="left")
        ctk.CTkButton(mini, text="Нито един", command=lambda: self._select_all(False), fg_color="transparent",
                      hover_color=T.CARD2, text_color=T.BLUE, font=T.fnt(11), height=24, width=90).pack(side="left")
        self._list_hint = ctk.CTkLabel(left, text="", font=T.fnt(11), text_color=T.MUTED, anchor="w", justify="left",
                                       wraplength=300)
        self.list_frame = ctk.CTkScrollableFrame(left, fg_color="transparent", scrollbar_button_color=T.CARD3,
                                                 scrollbar_button_hover_color="#3A4252")
        self.list_frame.grid(row=3, column=0, sticky="nsew", padx=6, pady=(2, 8))
        self.list_frame.grid_columnconfigure(0, weight=1)

        # десен панел
        right = ctk.CTkFrame(body, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(0, weight=3)
        right.grid_rowconfigure(1, weight=2)
        right.grid_columnconfigure(0, weight=1)

        chart_card = ctk.CTkFrame(right, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        chart_card.grid(row=0, column=0, sticky="nsew", pady=(0, 10))
        chart_card.grid_rowconfigure(0, weight=1)
        chart_card.grid_columnconfigure(0, weight=1)
        self.chart = TimeChart(chart_card, height=290)
        self.chart.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        self.chart.show_message("Кликнете върху параметър в таблицата, за да го покажете на графиката (до 3).")

        table_card = ctk.CTkFrame(right, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        table_card.grid(row=1, column=0, sticky="nsew")
        table_card.grid_rowconfigure(1, weight=1)
        table_card.grid_columnconfigure(0, weight=1)
        thead = ctk.CTkFrame(table_card, fg_color="transparent")
        thead.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 2))
        ctk.CTkLabel(thead, text="АКТИВНИ ПАРАМЕТРИ", font=T.fnt(10, "bold"), text_color=T.MUTED).pack(side="left")
        ctk.CTkLabel(thead, text="Клик върху ред = покажи/скрий на графиката", font=T.fnt(10),
                     text_color=T.DIM).pack(side="right")
        tframe, self.tree = make_tree(table_card, [
            ("mark", "", 24, "center", False),
            ("name", "Параметър", 270, "w", True),
            ("value", "Стойност", 100, "e", False),
            ("unit", "Единица", 68, "w", False),
        ], height=7)
        tframe.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        for i, col in enumerate(T.CHART_COLORS):
            self.tree.tag_configure(f"c{i}", foreground=col)
        self.tree.tag_configure("plain", foreground=T.TEXT)
        self.tree.bind("<Button-1>", self._row_clicked)

    # ------------------------------------------------------------- помощни
    def _name_unit(self, key: str) -> tuple[str, str]:
        if self.source == SRC_HONDA:
            s = pgfi.BY_KEY.get(key)
            return (s.name, s.unit) if s else (key, "")
        p = obd_pids.PIDS.get(int(key))
        return (p.name, p.unit) if p else (key, "")

    def _ordered_active(self) -> list[str]:
        act = self.active[self.source]
        if self.source == SRC_HONDA:
            return [s.key for s in pgfi.SIGNALS if s.key in act]
        return [str(p.pid) for p in obd_pids.PIDS.values() if str(p.pid) in act]

    def _supported_obd(self) -> list[obd_pids.Pid]:
        b = self.app.backend
        if not b.connected:
            return []
        return [p for p in obd_pids.PIDS.values() if p.pid in b.supported_pids]

    def _defaults_for(self, src: str) -> set[str]:
        if src == SRC_OBD:
            return {str(p.pid) for p in self._supported_obd() if p.default}
        return {s.key for s in pgfi.SIGNALS if s.default}

    def _set_status(self, text: str, color: str | None = None) -> None:
        self.lbl_status.configure(text=text, text_color=color or T.MUTED)

    # ------------------------------------------------------------ списък
    def _rebuild_list(self) -> None:
        for w in self.list_frame.winfo_children():
            w.destroy()
        self._checks.clear()
        query = self.entry_search.get().strip().lower()
        if not self.app.backend.connected:
            ctk.CTkLabel(self.list_frame, text="Няма връзка.\nСвържете се с адаптера (вляво), за да видите наличните параметри.",
                         font=T.fnt(12), text_color=T.MUTED, justify="left", wraplength=280,
                         anchor="w").grid(row=0, column=0, sticky="w", padx=8, pady=8)
            return
        if self.source == SRC_OBD:
            items = [(str(p.pid), p.name, p.unit, p.category) for p in self._supported_obd()]
        else:
            items = [(s.key, s.name, s.unit, "Honda PGM-FI (DID 0x2610)") for s in pgfi.SIGNALS]
        if query:
            items = [it for it in items if query in it[1].lower() or query in it[0].lower()]
        if not items:
            ctk.CTkLabel(self.list_frame, text="Няма съвпадащи параметри.", font=T.fnt(12), text_color=T.MUTED,
                         anchor="w").grid(row=0, column=0, sticky="w", padx=8, pady=8)
            return
        row = 0
        last_cat = None
        for key, name, unit, cat in items:
            if cat != last_cat and self.source == SRC_OBD:
                ctk.CTkLabel(self.list_frame, text=cat.upper(), font=T.fnt(9, "bold"), text_color=T.DIM,
                             anchor="w").grid(row=row, column=0, sticky="ew", padx=8, pady=(10 if row else 2, 2))
                row += 1
                last_cat = cat
            var = tk.BooleanVar(value=key in self.active[self.source])
            text = f"{name}  ({unit})" if unit else name
            if len(text) > 37:
                text = text[:36].rstrip() + "…"
            cb = ctk.CTkCheckBox(
                self.list_frame, text=text, variable=var, command=lambda k=key, v=var: self._toggle_active(k, v),
                font=T.fnt(12), text_color=T.TEXT, fg_color=T.ACCENT, hover_color=T.ACCENT_HOVER,
                border_color="#4A5262", checkmark_color="#FFFFFF", checkbox_width=18, checkbox_height=18,
                corner_radius=4, border_width=2, onvalue=True, offvalue=False)
            cb.grid(row=row, column=0, sticky="w", padx=8, pady=4)
            self._checks[key] = cb
            row += 1

    def _toggle_active(self, key: str, var: tk.BooleanVar) -> None:
        if var.get():
            self.active[self.source].add(key)
        else:
            self.active[self.source].discard(key)
            if key in self.chart_keys[self.source]:
                self.chart_keys[self.source].remove(key)
        self.data.pop(key, None)
        self.series.pop(key, None)
        self._rebuild_table()
        self._update_chart()

    def _select_all(self, select: bool) -> None:
        for key, cb in self._checks.items():
            cb.select() if select else cb.deselect()
            if select:
                self.active[self.source].add(key)
            else:
                self.active[self.source].discard(key)
        if not select:
            self.chart_keys[self.source] = []
        self._rebuild_table()
        self._update_chart()

    # ------------------------------------------------------------- таблица
    def _row_values(self, key: str) -> tuple:
        name, unit = self._name_unit(key)
        val = self.data.get(key, (None, 0.0))[0]
        shown = obd_pids.format_value(val, unit) if val is not None else "—"
        chart = self.chart_keys[self.source]
        mark = "●" if key in chart else ""
        return (mark, name, shown, unit)

    def _row_tags(self, key: str) -> tuple:
        chart = self.chart_keys[self.source]
        if key in chart:
            return (f"c{chart.index(key)}",)
        return ("plain",)

    def _rebuild_table(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for key in self._ordered_active():
            self.tree.insert("", "end", iid=key, values=self._row_values(key), tags=self._row_tags(key))

    def _refresh_row(self, key: str) -> None:
        if self.tree.exists(key):
            self.tree.item(key, values=self._row_values(key), tags=self._row_tags(key))

    def _row_clicked(self, event) -> None:
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        keys = self.chart_keys[self.source]
        if iid in keys:
            keys.remove(iid)
        else:
            if len(keys) >= 3:
                self._set_status("На графиката може да покажете до 3 параметъра.", T.WARN)
                return
            keys.append(iid)
        self.tree.selection_remove(self.tree.selection())
        for k in self._ordered_active():
            self._refresh_row(k)
        self._update_chart()

    def _clear_chart(self) -> None:
        self.chart_keys[self.source] = []
        self.series.clear()
        for k in self._ordered_active():
            self._refresh_row(k)
        self._update_chart()

    # ------------------------------------------------------------- графика
    def _update_chart(self) -> None:
        keys = [k for k in self.chart_keys[self.source] if k in self.active[self.source]]
        if not keys:
            self.chart.show_message("Кликнете върху параметър в таблицата, за да го покажете на графиката (до 3).")
            return
        series = []
        for i, k in enumerate(keys):
            name, unit = self._name_unit(k)
            val = self.data.get(k, (None, 0.0))[0]
            series.append({"name": name, "unit": unit, "color": T.CHART_COLORS[i % 3],
                           "points": list(self.series.get(k, ())), "value": val if isinstance(val, (int, float)) else None})
        self.chart.set_data(series, 60.0)

    def _schedule_tick(self) -> None:
        if self._tick_job is not None:
            try:
                self.after_cancel(self._tick_job)
            except Exception:  # noqa: BLE001
                pass
        self._tick_job = self.after(250, self._tick)

    def _tick(self) -> None:
        self._tick_job = None
        if self.worker is None:
            return
        if self._dirty:
            self._dirty = False
            self._update_chart()
        self._schedule_tick()

    # ------------------------------------------------------------- работен цикъл
    def _toggle_run(self) -> None:
        if self.worker is not None:
            self._stop_worker()
            self._set_status("Спряно.")
            return
        self._start()

    def _start(self) -> None:
        if not self.app.require_connection():
            return
        active = self._ordered_active()
        if not active:
            messagebox.showinfo("Живи данни", "Изберете поне един параметър от списъка вляво.", parent=self)
            return
        self._stop_worker()
        self.series.clear()
        self._gen += 1
        gen = self._gen
        b = self.app.backend
        if self.source == SRC_OBD:
            tasks = [(k, (lambda pid=int(k): b.read_pid(pid, 1.0))) for k in active]
            period = 0.2
        else:
            tasks = [("honda", b.honda_read_pgfi)]
            period = 0.05
        self.worker = PollWorker(
            tasks,
            on_sample=lambda ts, k, v: self.app.post(self._on_sample, gen, ts, k, v),
            on_error=lambda k, e: self.app.post(self._on_error, gen, k, e),
            gap=0.02, period=period, name="live-poll",
        )
        self.worker.start()
        self.btn_run.configure(text="Стоп")
        self._set_status(f"● Четене… ({len(active)})", T.OK)
        self._dirty = True
        self._schedule_tick()

    def _stop_worker(self) -> None:
        self._gen += 1
        w = self.worker
        self.worker = None
        if w is not None:
            w.stop()
        if self._tick_job is not None:
            try:
                self.after_cancel(self._tick_job)
            except Exception:  # noqa: BLE001
                pass
            self._tick_job = None
        self._close_record(silent=True)
        try:
            self.btn_run.configure(text="Старт")
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------- данни
    def _on_sample(self, gen: int, ts: float, key: str, val) -> None:
        if gen != self._gen or self.worker is None:
            return
        if self.source == SRC_HONDA and key == "honda":
            values = val if isinstance(val, dict) else {}
            for k in self._ordered_active():
                v = values.get(k)
                self.data[k] = (v, ts)
                if isinstance(v, (int, float)):
                    if k in self.chart_keys[SRC_HONDA]:
                        self.series.setdefault(k, deque(maxlen=2400)).append((ts, float(v)))
                        self._dirty = True
                self._refresh_row(k)
                self._csv_row(ts, k, v)
        else:
            pid_key = key
            self.data[pid_key] = (val, ts)
            if isinstance(val, (int, float)) and pid_key in self.chart_keys[SRC_OBD]:
                self.series.setdefault(pid_key, deque(maxlen=2400)).append((ts, float(val)))
                self._dirty = True
            self._refresh_row(pid_key)
            self._csv_row(ts, pid_key, val)

    def _on_error(self, gen: int, key: str, exc: Exception) -> None:
        if gen != self._gen or self.worker is None:
            return
        self._stop_worker()
        if self.source == SRC_HONDA and self.app.backend.pgfi_address is None:
            self._set_status("Няма отговор — първо сканирайте модулите (страница „Модули“)", T.DANGER)
        else:
            self._set_status(f"Грешка: {str(exc)[:60]}", T.DANGER)
        self.app.log(f"Живи данни: грешка при {key}: {exc}")

    # ------------------------------------------------------------- CSV запис
    def _csv_row(self, ts: float, key: str, val) -> None:
        rec = self._rec
        if rec is None or val is None:
            return
        name, unit = self._name_unit(key)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)) + f".{int(ts * 1000) % 1000:03d}"
        shown = obd_pids.format_value(val, unit) if isinstance(val, (int, float)) else str(val)
        src = "OBD-II" if self.source == SRC_OBD else "Honda PGM-FI"
        try:
            rec["writer"].writerow([stamp, src, key, name, shown, unit])
            rec["rows"] += 1
            now = time.monotonic()
            if now - rec["flushed"] > 1.0:
                rec["fh"].flush()
                rec["flushed"] = now
        except Exception as exc:  # noqa: BLE001
            self.app.log(f"Грешка при запис в CSV: {exc}")
            self._close_record(silent=True)

    def _toggle_record(self) -> None:
        if self._rec is not None:
            path, rows = self._close_record()
            if path:
                self._set_status(f"Записът е спрян: {path.name} ({rows} реда)")
            else:
                self._set_status("Записът е спрян.")
            return
        if self.worker is None:
            messagebox.showinfo("Запис CSV", "Първо стартирайте четенето (бутон „Старт“).", parent=self)
            return
        try:
            folder = logs_dir()
            path = folder / f"live_{time.strftime('%Y%m%d_%H%M%S')}.csv"
            fh = open(path, "w", newline="", encoding="utf-8-sig")
            writer = csv.writer(fh, delimiter=";")
            writer.writerow(["време", "източник", "ключ", "параметър", "стойност", "единица"])
            self._rec = {"fh": fh, "writer": writer, "path": path, "rows": 0, "flushed": time.monotonic()}
            self.btn_rec.configure(text="■ Спри записа", fg_color=T.ACCENT_DARK, text_color="#FF9A9E",
                                   border_color="#5A2427")
            self._set_status(f"● Запис: {path.name}", T.DANGER)
            self.app.log(f"Запис на живи данни: {path}")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Запис CSV", f"Не мога да създам файл за запис:\n{exc}", parent=self)

    def _close_record(self, silent: bool = False) -> tuple:
        rec = self._rec
        self._rec = None
        try:
            self.btn_rec.configure(text="● Запис CSV", fg_color=T.CARD2, text_color=T.TEXT, border_color=T.BORDER)
        except Exception:  # noqa: BLE001
            pass
        if rec is None:
            return None, 0
        try:
            rec["fh"].close()
        except Exception:  # noqa: BLE001
            pass
        return rec["path"], rec["rows"]

    # ------------------------------------------------------------- събития
    def _source_changed(self, value: str) -> None:
        new = SRC_HONDA if value == SEG_VALUES[1] else SRC_OBD
        if new == self.source:
            return
        self._stop_worker()
        self.source = new
        self.data.clear()
        self.series.clear()
        self.entry_search.delete(0, "end")
        self._rebuild_list()
        self._rebuild_table()
        self._update_chart()
        if self.app.backend.connected:
            self._set_status("Изберете параметри и натиснете „Старт“.")
        else:
            self._set_status("Свържете се, за да четете живи данни.")

    def on_connection_changed(self, connected: bool) -> None:
        self._stop_worker()
        self.data.clear()
        self.series.clear()
        self.active[SRC_OBD] = self._defaults_for(SRC_OBD) if connected else set()
        self.active[SRC_HONDA] = self._defaults_for(SRC_HONDA) if connected else set()
        self.chart_keys[SRC_OBD] = []
        self.chart_keys[SRC_HONDA] = []
        self._rebuild_list()
        self._rebuild_table()
        self._update_chart()
        if connected:
            src_txt = "Honda PGM-FI" if self.source == SRC_HONDA else "OBD-II"
            n = len(self.active[self.source])
            self._set_status(f"Готово за старт: {src_txt}, {n} параметъра")
        else:
            self._set_status("Свържете се, за да четете живи данни.")

    def stop_now(self, note: str | None = None) -> None:
        """Спира четенето (извиква се от други страници преди диагностична операция)."""
        was_running = self.worker is not None
        self._stop_worker()
        if was_running:
            self._set_status(note or "Спряно (пуснато е друго действие).")

    def on_show(self) -> None:
        # ако връзката се е променила, списъкът може да е остарял
        b = self.app.backend
        if not b.connected and self._checks:
            self._rebuild_list()
            self._rebuild_table()
        elif b.connected and not self.worker:
            self._rebuild_list()
            self._rebuild_table()
            self._update_chart()

    def on_hide(self) -> None:
        self._stop_worker()
        if self.app.backend.connected:
            self._set_status("Спряно (страницата е скрита).")
        else:
            self._set_status("Свържете се, за да четете живи данни.")
