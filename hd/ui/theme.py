"""Цветова тема, шрифтове и стилове за интерфейса."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

BG = "#0F1115"
SIDEBAR = "#14171D"
CARD = "#191D25"
CARD2 = "#20252F"
CARD3 = "#272D3A"
BORDER = "#2A303C"
HOVER = "#2B3240"
TEXT = "#F2F4F8"
MUTED = "#8C95A8"
DIM = "#5F6878"
ACCENT = "#E11D2E"
ACCENT_HOVER = "#F03A4B"
ACCENT_DARK = "#34131A"
ACCENT_DARK_HOVER = "#42161F"
OK = "#35C46A"
OK_DARK = "#12301F"
WARN = "#F5A623"
WARN_DARK = "#3A2A10"
DANGER = "#FF5A5F"
DANGER_DARK = "#3A1618"
BLUE = "#4DA3FF"
PURPLE = "#B388FF"
CYAN = "#3FD0DC"
YELLOW = "#FFD166"
CHART_COLORS = ["#FF6B6B", "#4DA3FF", "#4ADE80"]

FONT = "Segoe UI"
MONO = "Consolas"

_font_cache: dict[tuple, ctk.CTkFont] = {}


def fnt(size: int = 13, weight: str = "normal", family: str = FONT) -> ctk.CTkFont:
    key = (family, size, weight)
    if key not in _font_cache:
        _font_cache[key] = ctk.CTkFont(family=family, size=size, weight=weight)
    return _font_cache[key]


def setup_ttk(root: tk.Misc) -> None:
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure(
        "Diag.Treeview",
        background=CARD,
        fieldbackground=CARD,
        foreground=TEXT,
        rowheight=30,
        borderwidth=0,
        relief="flat",
        font=(FONT, 10),
    )
    style.configure(
        "Diag.Treeview.Heading",
        background=CARD2,
        foreground=MUTED,
        relief="flat",
        borderwidth=0,
        font=(FONT, 9, "bold"),
        padding=(8, 7),
    )
    style.map(
        "Diag.Treeview",
        background=[("selected", "#2F3A4D")],
        foreground=[("selected", "#FFFFFF")],
    )
    style.map("Diag.Treeview.Heading", background=[("active", CARD3)])
    style.layout("Diag.Treeview", [("Diag.Treeview.treearea", {"sticky": "nswe"})])


def card(parent, **kw) -> ctk.CTkFrame:
    opts = dict(fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDER)
    opts.update(kw)
    return ctk.CTkFrame(parent, **opts)


def primary_btn(parent, text, command, **kw) -> ctk.CTkButton:
    opts = dict(text=text, command=command, fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="#FFFFFF",
                corner_radius=8, height=36, font=fnt(13, "bold"))
    opts.update(kw)
    return ctk.CTkButton(parent, **opts)


def secondary_btn(parent, text, command, **kw) -> ctk.CTkButton:
    opts = dict(text=text, command=command, fg_color=CARD2, hover_color=HOVER, text_color=TEXT,
                corner_radius=8, height=36, border_width=1, border_color=BORDER, font=fnt(13))
    opts.update(kw)
    return ctk.CTkButton(parent, **opts)


def danger_btn(parent, text, command, **kw) -> ctk.CTkButton:
    opts = dict(text=text, command=command, fg_color=DANGER_DARK, hover_color="#4E1D20", text_color="#FF8A8D",
                corner_radius=8, height=36, border_width=1, border_color="#5A2427", font=fnt(13, "bold"))
    opts.update(kw)
    return ctk.CTkButton(parent, **opts)
