"""Собствени графични елементи: датчици, графика, карти, потвърждаващ диалог, таблици."""
from __future__ import annotations

import math
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import customtkinter as ctk

from . import theme as T


# --------------------------------------------------------------------- карти
class StatCard(ctk.CTkFrame):
    def __init__(self, parent, title: str, value: str = "—", hint: str = "", value_size: int = 20,
                 wraplength: int = 270, **kw):
        super().__init__(parent, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER, **kw)
        self.grid_columnconfigure(0, weight=1)
        self._title = ctk.CTkLabel(self, text=title.upper(), font=T.fnt(10, "bold"), text_color=T.MUTED, anchor="w")
        self._title.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 2))
        self._value = ctk.CTkLabel(self, text=value, font=T.fnt(value_size, "bold"), text_color=T.TEXT,
                                   anchor="w", justify="left", wraplength=wraplength)
        self._value.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 2))
        self._hint = ctk.CTkLabel(self, text=hint, font=T.fnt(11), text_color=T.MUTED, anchor="w",
                                  justify="left", wraplength=wraplength)
        self._hint.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 12))

    def set(self, value: str, hint: str | None = None, color: str | None = None,
            value_color: str | None = None) -> None:
        self._value.configure(text=value)
        if hint is not None:
            self._hint.configure(text=hint)
        if color is not None:
            self._hint.configure(text_color=color)
        if value_color is not None:
            self._value.configure(text_color=value_color)


# -------------------------------------------------------------------- датчик
class Gauge(tk.Canvas):
    """Полукръгов аналогов датчик, изчертан върху Canvas."""

    def __init__(self, parent, title: str, unit: str, vmin: float, vmax: float, ticks: int = 6,
                 decimals: int = 0, color: str = T.ACCENT, width: int = 252, height: int = 204,
                 bg: str = T.CARD, warn_above: float | None = None):
        super().__init__(parent, width=width, height=height, bg=bg, highlightthickness=0, bd=0)
        self.title, self.unit, self.vmin, self.vmax = title, unit, vmin, vmax
        self.ticks, self.decimals, self.color = ticks, decimals, color
        self.cx, self.cy, self.r = width / 2, height * 0.60, 70.0
        self.warn_above = warn_above
        self._value: float | str | None = None
        self._draw_static()

    def _ang(self, f: float) -> float:
        return 210.0 - 240.0 * max(0.0, min(1.0, f))

    def _pt(self, ang_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(ang_deg)
        return self.cx + radius * math.cos(a), self.cy - radius * math.sin(a)

    def _draw_static(self) -> None:
        cx, cy, r = self.cx, self.cy, self.r
        self.create_text(cx, 10, text=self.title, fill=T.MUTED, font=(T.FONT, 10, "bold"))
        self.create_arc(cx - r, cy - r, cx + r, cy + r, start=210, extent=-240, style="arc",
                        outline=T.CARD3, width=11)
        for i in range(self.ticks * 4 + 1):
            f = i / (self.ticks * 4)
            ang = self._ang(f)
            major = i % 4 == 0
            p1 = self._pt(ang, r + (7 if major else 4))
            p2 = self._pt(ang, r - (3 if major else 1))
            self.create_line(*p1, *p2, fill=T.MUTED if major else "#3B4252", width=2 if major else 1)
            if major:
                val = self.vmin + (self.vmax - self.vmin) * f
                lx, ly = self._pt(ang, r + 18)
                txt = f"{val:.0f}" if self.decimals == 0 else f"{val:.1f}"
                self.create_text(lx, ly, text=txt, fill=T.MUTED, font=(T.FONT, 8))
        self.create_text(cx, cy + 67, text=self.unit, fill=T.MUTED, font=(T.FONT, 10))

    def set_value(self, value) -> None:
        self.delete("dyn")
        if value is None or isinstance(value, str):
            self._value = None
            self.create_text(self.cx, self.cy + 42, text="—", fill=T.DIM, font=(T.FONT, 24, "bold"), tags="dyn")
            return
        try:
            v = float(value)
        except (TypeError, ValueError):
            return
        self._value = v
        f = (max(self.vmin, min(self.vmax, v)) - self.vmin) / (self.vmax - self.vmin)
        cx, cy, r = self.cx, self.cy, self.r
        color = self.color
        if self.warn_above is not None and v >= self.warn_above:
            color = T.DANGER
        if f > 0.004:
            self.create_arc(cx - r, cy - r, cx + r, cy + r, start=210, extent=-240 * f, style="arc",
                            outline=color, width=11, tags="dyn")
        ang = self._ang(f)
        x2, y2 = self._pt(ang, r - 22)
        self.create_line(cx, cy, x2, y2, fill=T.TEXT, width=3, capstyle=tk.ROUND, tags="dyn")
        self.create_oval(cx - 6, cy - 6, cx + 6, cy + 6, fill=T.TEXT, outline=T.CARD, width=2, tags="dyn")
        txt = f"{v:,.0f}".replace(",", " ") if self.decimals == 0 else f"{v:.{self.decimals}f}"
        self.create_text(cx, cy + 41, text=txt, fill=T.TEXT, font=(T.FONT, 23, "bold"), tags="dyn")


# ------------------------------------------------------------------- графика
def _short(v: float) -> str:
    a = abs(v)
    if a >= 1000:
        return f"{v / 1000:.1f}k"
    if a >= 100:
        return f"{v:.0f}"
    if a >= 10:
        return f"{v:.1f}"
    return f"{v:.2f}".rstrip("0").rstrip(".") or "0"


class TimeChart(tk.Canvas):
    """Времева графика с до 3 реда, всеки със своя скала и цвят."""

    def __init__(self, parent, height: int = 320, bg: str = T.CARD):
        super().__init__(parent, height=height, bg=bg, highlightthickness=0, bd=0)
        self._series: list[dict] = []
        self._message = "Няма избрани параметри за графиката."
        self._window = 60.0
        self._legend_font: tkfont.Font | None = None
        self.bind("<Configure>", lambda _e: self._redraw())

    def show_message(self, message: str) -> None:
        self._series = []
        self._message = message
        self._redraw()

    def set_data(self, series: list[dict], window: float = 60.0) -> None:
        self._series = series
        self._window = window
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 60 or h < 60:
            return
        if not self._series:
            self.create_text(w / 2, h / 2, text=self._message, fill=T.MUTED, font=(T.FONT, 12))
            return
        L, R, Tp, B = 62, 18, 40, 28
        pw, ph = w - L - R, h - Tp - B
        if pw < 40 or ph < 30:
            return
        # времеви обхват
        all_pts = [p for s in self._series for p in s.get("points", [])]
        if not all_pts:
            self.create_text(w / 2, h / 2, text="Чакане на данни…", fill=T.MUTED, font=(T.FONT, 12))
            self._draw_legend(w)
            return
        t_end = max(p[0] for p in all_pts)
        t_first = min(p[0] for p in all_pts)
        span = min(self._window, max(2.0, t_end - t_first))
        t_start = t_end - span

        def px(t: float) -> float:
            return L + (t - t_start) / span * pw

        # мрежа
        for i in range(5):
            y = Tp + ph * i / 4
            self.create_line(L, y, w - R, y, fill="#232935")
        for j in range(5):
            x = L + pw * j / 4
            self.create_line(x, Tp, x, Tp + ph, fill="#232935")
            if j == 4:
                label = "сега"
            else:
                tick = span * (4 - j) / 4
                label = f"-{tick:.1f} с" if span < 8 else f"-{tick:.0f} с"
            self.create_text(x, h - 10, text=label, fill=T.MUTED, font=(T.FONT, 8),
                             anchor="e" if j == 4 else "center")
        # серии
        for idx, s in enumerate(self._series):
            pts = [p for p in s.get("points", []) if p[0] >= t_start - 0.001]
            if not pts:
                continue
            vals = [p[1] for p in pts]
            lo, hi = min(vals), max(vals)
            if hi - lo < 1e-9:
                pad = max(0.5, abs(hi) * 0.1, 1.0)
                lo, hi = lo - pad, hi + pad
            else:
                pad = (hi - lo) * 0.10
                lo, hi = lo - pad, hi + pad
            if len(pts) > 700:
                step = len(pts) / 700.0
                pts = [pts[int(i * step)] for i in range(700)] + [pts[-1]]
            coords = []
            for t, v in pts:
                coords.extend((px(t), Tp + ph * (1 - (v - lo) / (hi - lo))))
            if len(coords) >= 4:
                self.create_line(*coords, fill=s["color"], width=2, smooth=False, capstyle=tk.ROUND,
                                 joinstyle=tk.ROUND)
            lx, ly = coords[-2], coords[-1]
            self.create_oval(lx - 3.5, ly - 3.5, lx + 3.5, ly + 3.5, fill=s["color"], outline=T.CARD)
            if idx == 0:  # лява ос за първата серия
                for i in range(5):
                    v = lo + (hi - lo) * (1 - i / 4)
                    y = Tp + ph * i / 4
                    self.create_text(L - 8, y, text=_short(v), fill=s["color"], font=(T.FONT, 8), anchor="e")
        self._draw_legend(w)

    def _draw_legend(self, w: int) -> None:
        if not self._series:
            return
        if self._legend_font is None:
            self._legend_font = tkfont.Font(family=T.FONT, size=10)
        f = self._legend_font
        n = max(1, len(self._series))
        maxw = max(90, (w - 28) // n - 26)
        x = 14
        for s in self._series:
            val = s.get("value")
            suffix = f": {_short(val)} {s['unit']}" if isinstance(val, (int, float)) else ""
            full = s["name"]
            name = full
            while len(name) > 4 and f.measure(name + suffix) > maxw:
                name = name[:-1]
            if name != full:
                name = name.rstrip(" …") + "…"
            text = name + suffix
            self.create_text(x, 17, text="●", fill=s["color"], font=(T.FONT, 12), anchor="w")
            self.create_text(x + 16, 17, text=text, fill=T.TEXT, font=(T.FONT, 10), anchor="w")
            x += 16 + f.measure(text) + 22


# -------------------------------------------------------------------- таблици
def make_tree(parent, columns: list[tuple[str, str, int, str, bool]], height: int = 10,
              selectmode: str = "browse", hscroll: bool = False) -> tuple[ctk.CTkFrame, ttk.Treeview]:
    """columns: (id, заглавие, ширина, anchor, stretch). hscroll=True добавя хоризонтален скролбар."""
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.grid_rowconfigure(0, weight=1)
    frame.grid_columnconfigure(0, weight=1)
    cols = [c[0] for c in columns]
    tree = ttk.Treeview(frame, columns=cols, show="headings", style="Diag.Treeview", height=height,
                        selectmode=selectmode)
    for cid, heading, width, anchor, stretch in columns:
        tree.heading(cid, text=heading, anchor=anchor)
        tree.column(cid, width=width, minwidth=40, anchor=anchor, stretch=stretch)
    sb = ctk.CTkScrollbar(frame, command=tree.yview, fg_color="transparent", button_color=T.CARD3,
                          button_hover_color="#3A4252", width=12)
    tree.configure(yscrollcommand=sb.set)
    tree.grid(row=0, column=0, sticky="nsew")
    sb.grid(row=0, column=1, sticky="ns", padx=(4, 0))
    if hscroll:
        hsb = ctk.CTkScrollbar(frame, orientation="horizontal", command=tree.xview, height=12,
                               fg_color="transparent", button_color=T.CARD3, button_hover_color="#3A4252")
        tree.configure(xscrollcommand=hsb.set)
        hsb.grid(row=1, column=0, sticky="ew", pady=(4, 0))
    return frame, tree


# ---------------------------------------------------------------- потвърждение
def ask_confirm(parent, title: str, message: str, yes: str = "Да", no: str = "Отказ",
                danger: bool = True) -> bool:
    """Модален диалог за потвърждение в стила на приложението."""
    top = parent.winfo_toplevel()
    dlg = ctk.CTkToplevel(top)
    dlg.title(title)
    dlg.configure(fg_color=T.CARD)
    dlg.resizable(False, False)
    dlg.transient(top)
    result = {"ok": False}
    width, height = 480, 250
    top.update_idletasks()
    x = top.winfo_rootx() + (top.winfo_width() - width) // 2
    y = top.winfo_rooty() + (top.winfo_height() - height) // 3
    dlg.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")

    inner = ctk.CTkFrame(dlg, fg_color="transparent")
    inner.pack(fill="both", expand=True, padx=22, pady=20)
    ctk.CTkLabel(inner, text=title, font=T.fnt(17, "bold"), text_color=T.TEXT, anchor="w",
                 justify="left").pack(fill="x")
    ctk.CTkLabel(inner, text=message, font=T.fnt(12), text_color="#C9D0DC", anchor="w", justify="left",
                 wraplength=width - 50).pack(fill="x", pady=(10, 16))
    row = ctk.CTkFrame(inner, fg_color="transparent")
    row.pack(side="bottom", fill="x")

    def close(ok: bool) -> None:
        result["ok"] = ok
        dlg.grab_release()
        dlg.destroy()

    yes_btn = T.danger_btn(row, yes, lambda: close(True), width=150, height=38) if danger else \
        T.primary_btn(row, yes, lambda: close(True), width=150, height=38)
    yes_btn.pack(side="right", padx=(8, 0))
    T.secondary_btn(row, no, lambda: close(False), width=110, height=38).pack(side="right")
    dlg.protocol("WM_DELETE_WINDOW", lambda: close(False))
    dlg.bind("<Escape>", lambda _e: close(False))
    dlg.bind("<Return>", lambda _e: close(False))
    dlg.after(30, lambda: (dlg.grab_set(), dlg.focus_force()))
    top.wait_window(dlg)
    return result["ok"]
