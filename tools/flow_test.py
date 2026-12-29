"""Сценариен GUI тест: потвърждения, изчистване, Honda живи данни, отчет, сваляне (с фалшив сървър).

Стартиране:  python tools/flow_test.py
"""
from __future__ import annotations

import builtins
import io
import os
import sys
import tempfile
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import customtkinter as ctk  # noqa: E402

TMP = tempfile.mkdtemp(prefix="hd_flow_")


def find_buttons(widget):
    out = []
    for w in widget.winfo_children():
        if isinstance(w, ctk.CTkButton):
            out.append(w)
        out.extend(find_buttons(w))
    return out


def click_dialog_button(app, text_part: str) -> bool:
    for w in app.winfo_children():
        if isinstance(w, ctk.CTkToplevel):
            for b in find_buttons(w):
                if text_part.lower() in str(b.cget("text")).lower():
                    b.invoke()
                    return True
    return False


def main() -> int:
    from hd.ui import page_report
    from hd.ui.app import HondaDiagApp

    app = HondaDiagApp()
    checks: list[tuple[str, bool, str]] = []

    def check(name, cond, extra=""):
        checks.append((name, bool(cond), extra))
        print(("OK   " if cond else "FAIL ") + name + (f" [{extra}]" if extra else ""))

    def pump(seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            app.update()
            time.sleep(0.01)

    def wait_until(cond, timeout=15.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            app.update()
            if cond():
                return True
            time.sleep(0.02)
        return False

    pump(0.5)
    app.connect()
    check("свързване (демо)", wait_until(lambda: app.backend.connected and not app._connecting, 10))

    # --- OBD четене и изчистване през диалог
    app.do_read_obd_dtcs()
    wait_until(lambda: "Готово" in app.pages["dashboard"].lbl_action.cget("text"), 10)
    check("OBD кодове прочетени", app.backend.obd_dtcs["stored"] == ["P0171", "P0301", "P0420"])
    app.pages["dashboard"].stop_polling()

    app.after(350, lambda: click_dialog_button(app, "Изчисти кодовете"))
    app.do_clear_obd()
    ok = wait_until(lambda: app.backend.obd_dtcs["stored"] == [] and "изчистени" in app.pages["dashboard"].lbl_action.cget("text").lower(), 10)
    check("OBD изчистване през диалог", ok, app.pages["dashboard"].lbl_action.cget("text")[:60])
    check("постоянният код остава", app.backend.obd_dtcs["permanent"] == ["P0420"])
    dtc_page = app.pages["dtc"]
    app.show_page("dtc")
    pump(0.3)
    rows = [dtc_page.tree.item(i, "values") for i in dtc_page.tree.get_children()]
    check("DTC таблица след изчистване", any("Няма записани" in r[2] or "P0420" in str(r) for r in rows), str(rows[:2]))

    # --- модули: сканиране, четене, идентификация, изчистване на ABS
    app.show_page("modules")
    mp = app.pages["modules"]
    pump(0.2)
    mp.start_scan()
    check("сканиране на модули", wait_until(lambda: not mp.scanning and len(mp.mods) == 5, 15))
    pump(0.6)
    check("идентификация на първия модул", bool(mp.mods[0].ident and mp.mods[0].ident.get("VIN")))
    mp.tree.selection_set("1")
    mp._on_select()
    pump(0.8)
    abs_mod = mp.mods[1]
    check("избран ABS модул", mp.selected is abs_mod and bool(abs_mod.ident), str(abs_mod.title))
    mp._read_codes()
    check("повторно четене на кодове", wait_until(lambda: not mp._actions_busy, 8))
    check("ABS кодове", [d.display for d in (abs_mod.dtcs or [])] == ["C0031-14", "C0020-12"])
    app.after(350, lambda: click_dialog_button(app, "Изчисти кодовете"))
    mp._clear_codes()
    ok = wait_until(lambda: not mp._actions_busy and abs_mod.dtcs == [], 8)
    check("изчистване на ABS кодове през диалог", ok, str(abs_mod.dtcs))
    rows = [mp.dtc_tree.item(i, "values") for i in mp.dtc_tree.get_children()]
    check("съобщение при празни кодове", any("Няма записани" in str(r) for r in rows), str(rows[:1]))
    mp._ident_clicked()
    check("идентификация по бутон", wait_until(lambda: abs_mod.address not in mp._pending_ident, 8))

    # --- живи данни (Honda PGM-FI)
    app.show_page("live")
    lp = app.pages["live"]
    pump(0.3)
    lp.seg_source.set("Honda PGM-FI (разширени)")
    lp._source_changed("Honda PGM-FI (разширени)")
    lp.chart_keys["honda"] = ["NE", "ECT"]
    lp._toggle_run()
    pump(2.2)
    check("Honda живи данни текат", isinstance(lp.data.get("NE", (None,))[0], float) and (lp.data["NE"][0] > 500), str(lp.data.get("NE")))
    lp._toggle_record()
    pump(1.5)
    lp._toggle_record()
    path, nrows = lp._rec["path"] if lp._rec else None, 0
    rec_path = lp.lbl_status.cget("text")
    check("CSV запис на Honda данни", "Записът е спрян" in rec_path, rec_path)
    lp.stop_now()
    # проверка на CSV файла
    from hd.paths import logs_dir
    csvs = sorted(logs_dir().glob("live_*.csv"), key=os.path.getmtime)
    if csvs:
        text = csvs[-1].read_text(encoding="utf-8-sig")
        check("CSV съдържа Honda редове", "Honda PGM-FI" in text and "Обороти" in text, f"{len(text.splitlines())} реда")
    else:
        check("CSV файл", False)

    # OBD живи данни + смяна на източника
    lp.seg_source.set("OBD-II (стандартни)")
    lp._source_changed("OBD-II (стандартни)")
    pump(0.2)
    lp._toggle_run()
    pump(1.6)
    check("OBD живи данни текат", isinstance(lp.data.get("12", (None,))[0], float), str(lp.data.get("12")))
    lp._toggle_run()
    pump(0.2)
    # връщане към Honda източника за отчета

    # --- отчет: запис във временна папка (без диалог)
    app.show_page("report")
    rp = app.pages["report"]
    pump(0.4)
    html_path = os.path.join(TMP, "report.html")
    txt_path = os.path.join(TMP, "report.txt")
    orig = page_report.filedialog.asksaveasfilename
    try:
        page_report.filedialog.asksaveasfilename = lambda **kw: html_path
        rp._save_html()
        page_report.filedialog.asksaveasfilename = lambda **kw: txt_path
        rp._save_txt()
    finally:
        page_report.filedialog.asksaveasfilename = orig
    html = builtins.open(html_path, encoding="utf-8").read() if os.path.exists(html_path) else ""
    txt = builtins.open(txt_path, encoding="utf-8").read() if os.path.exists(txt_path) else ""
    check("HTML отчет записан", "P0420" in html and "0x0E" in html and "0x28" in html and "Няма записани кодове" in html,
          f"{len(html)} знака")
    check("TXT отчет записан", "ДИАГНОСТИЧЕН ОТЧЕТ" in txt and "0x28" in txt, f"{len(txt)} знака")

    # --- тест на изтеглянето на Honda Diagnostic Suite с фалшив сървър
    fake_dir = os.path.join(TMP, "fake_net")
    os.makedirs(fake_dir, exist_ok=True)
    zip_src = os.path.join(fake_dir, "hondascan-9.9.9-windows-x86_64.zip")
    with zipfile.ZipFile(zip_src, "w") as zf:
        zf.writestr("hondascan-9.9.9/hondascan-gui.exe", b"MZ fake")
        zf.writestr("hondascan-9.9.9/hondascan.exe", b"MZ fake")
    zip_bytes = builtins.open(zip_src, "rb").read()
    import hashlib
    import json as _json
    sha = hashlib.sha256(zip_bytes).hexdigest()
    base = "http://fake.local"

    class _Resp(io.BytesIO):
        def __init__(self, data, headers=None):
            super().__init__(data)
            self.headers = headers or {}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if url.endswith("/releases/latest"):
            body = _json.dumps({"tag_name": "v9.9.9", "assets": [
                {"name": "hondascan-9.9.9-windows-x86_64.zip", "browser_download_url": base + "/asset.zip"}]}).encode()
            return _Resp(body)
        if url.endswith("/asset.zip.sha256"):
            return _Resp(f"{sha}  asset.zip\n".encode())
        if url.endswith("/asset.zip"):
            return _Resp(zip_bytes, {"Content-Length": str(len(zip_bytes))})
        raise OSError("404 " + url)

    # пренасочваме downloads/app_data към временна папка
    from hd.ui import page_about
    import urllib.request
    old_urlopen = urllib.request.urlopen
    old_dl, old_ad = page_about.downloads_dir, page_about.app_data_dir
    urllib.request.urlopen = fake_urlopen
    page_about.downloads_dir = lambda: __import__("pathlib").Path(fake_dir)
    page_about.app_data_dir = lambda: __import__("pathlib").Path(os.path.join(TMP, "appdata"))
    try:
        ap = app.pages["about"]
        app.show_page("about")
        pump(0.2)
        ap._start_download()
        ok = wait_until(lambda: (not ap._downloading) and ap._dl_result is not None, 10)
        res = ap._dl_result or {}
        check("изтегляне/разархивиране (фалшив сървър)", ok and os.path.exists(os.path.join(res.get("dir", ""), "hondascan-gui.exe")) and res.get("verified") is True, str(res))
        check("бутоните са активни след изтегляне", str(ap.btn_run.cget("state")) == "normal")
    finally:
        urllib.request.urlopen = old_urlopen
        page_about.downloads_dir, page_about.app_data_dir = old_dl, old_ad

    # прекъсване
    app.disconnect()
    check("прекъсване", wait_until(lambda: not app.backend.connected and not app._connecting, 8))
    pump(0.3)
    app._on_close()

    failed = [c for c in checks if not c[1]]
    print(f"\n{len(checks) - len(failed)}/{len(checks)} проверки успешни")
    if failed:
        print("ПРОВАЛИ:", [c[0] for c in failed])
        return 1
    print("FLOW TEST OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
