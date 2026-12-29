"""Автоматичен smoke тест на GUI с демо симулатора + екранни снимки.

Употреба:  python tools/smoke_gui.py [изходна_папка]
"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.environ.get("TEMP", "."), "honda_shots")
os.makedirs(OUT, exist_ok=True)

from hd.ui.app import HondaDiagApp  # noqa: E402


def main() -> int:
    app = HondaDiagApp()

    def pump(seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            try:
                app.update()
            except Exception as exc:  # noqa: BLE001
                print("update error:", exc)
                break
            time.sleep(0.01)

    def shot(name: str) -> None:
        try:
            from PIL import ImageGrab
            app.update_idletasks()
            app.update()
            x, y = app.winfo_rootx(), app.winfo_rooty()
            w, h = app.winfo_width(), app.winfo_height()
            img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
            path = os.path.join(OUT, name)
            img.save(path)
            print("screenshot:", path, img.size)
        except Exception as exc:  # noqa: BLE001
            print("screenshot failed:", exc)

    def wait_until(cond, timeout=15.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            app.update()
            if cond():
                return True
            time.sleep(0.02)
        return False

    pump(0.6)
    shot("01_dashboard_empty.png")

    app.connect()
    ok = wait_until(lambda: app.backend.connected and not app._connecting, 10)
    print("connected:", ok, "| vin:", app.backend.vin, "| proto:", app.backend.protocol_text)
    pump(1.8)
    shot("02_dashboard_connected.png")

    app.do_read_obd_dtcs()
    ok = wait_until(lambda: "Готово" in app.pages["dashboard"].lbl_action.cget("text") or "Грешка" in app.pages["dashboard"].lbl_action.cget("text"), 10)
    print("obd read:", ok, "|", app.pages["dashboard"].lbl_action.cget("text"))
    pump(0.4)

    app.show_page("dtc")
    pump(0.8)
    shot("03_dtc.png")

    app.show_page("live")
    pump(0.6)
    live = app.pages["live"]
    live.chart_keys["obd"] = ["12", "5", "10"]
    live._toggle_run()
    pump(4.0)
    live._toggle_record()
    pump(1.2)
    live._toggle_record()
    shot("04_live.png")
    print("live status:", live.lbl_status.cget("text"))
    live._toggle_run()
    pump(0.3)

    app.show_page("modules")
    pump(0.3)
    app.pages["modules"].start_scan()
    ok = wait_until(lambda: not app.pages["modules"].scanning, 15)
    pump(1.2)
    print("scan done:", ok, "| modules:", [(m.address_text, m.title, len(m.dtcs or [])) for m in app.pages["modules"].mods])
    shot("05_modules.png")
    mods = app.pages["modules"]
    mods.tree.selection_set("1")
    mods._on_select()
    pump(1.0)
    shot("06_modules_abs.png")

    app.show_page("report")
    pump(0.8)
    shot("07_report.png")

    app.show_page("about")
    pump(0.8)
    shot("08_about.png")

    app.show_page("dashboard")
    pump(1.0)

    # проверка на отчет
    from hd.report import build_report, render_html, render_text
    data = build_report(app.backend)
    html = render_html(data)
    txt = render_text(data)
    print("report html chars:", len(html), "| text chars:", len(txt), "| modules in report:", len(data["modules"]))

    # прекъсване
    app.disconnect()
    ok = wait_until(lambda: not app.backend.connected and not app._connecting, 8)
    print("disconnected:", ok)
    pump(0.4)
    shot("09_dashboard_after_disconnect.png")

    app._on_close()
    print("SMOKE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
