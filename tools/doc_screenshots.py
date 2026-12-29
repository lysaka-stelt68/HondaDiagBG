"""Прави екранни снимки за документацията с демо симулатора: python tools/doc_screenshots.py"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "docs", "screenshots")
os.makedirs(OUT, exist_ok=True)


def main() -> int:
    from PIL import ImageGrab
    from hd.ui.app import HondaDiagApp

    app = HondaDiagApp()
    app.geometry("1280x755+10+10")
    app.attributes("-topmost", True)

    def pump(sec: float) -> None:
        end = time.time() + sec
        while time.time() < end:
            app.update()
            time.sleep(0.01)

    def wait(cond, timeout: float = 15.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            app.update()
            if cond():
                return True
            time.sleep(0.02)
        return False

    def shot(name: str) -> None:
        app.lift()
        app.update()
        x, y = app.winfo_rootx(), app.winfo_rooty()
        w, h = app.winfo_width(), app.winfo_height()
        ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(os.path.join(OUT, name))
        print("saved", name, w, h)

    pump(0.6)
    app.connect()
    wait(lambda: app.backend.connected and not app._connecting)
    app.do_read_obd_dtcs()
    wait(lambda: "Готово" in app.pages["dashboard"].lbl_action.cget("text"))
    pump(1.2)
    shot("dashboard.png")
    app.pages["dashboard"].stop_polling()

    app.show_page("dtc")
    pump(0.6)
    p = app.pages["dtc"]
    if p.tree.exists("r2"):
        p.tree.selection_set("r2")
    pump(0.3)
    shot("dtc.png")

    app.show_page("modules")
    mp = app.pages["modules"]
    pump(0.3)
    mp.start_scan()
    wait(lambda: not mp.scanning)
    pump(0.9)
    mp.tree.selection_set("1")
    mp._on_select()
    pump(1.0)
    shot("modules.png")

    app.show_page("live")
    lp = app.pages["live"]
    pump(0.4)
    lp.chart_keys["obd"] = ["12", "5"]
    lp._toggle_run()
    pump(6.0)
    shot("live.png")
    lp._toggle_run()
    pump(0.3)

    app.show_page("report")
    pump(0.8)
    shot("report.png")

    app.show_page("about")
    pump(0.8)
    shot("about.png")
    app._on_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
