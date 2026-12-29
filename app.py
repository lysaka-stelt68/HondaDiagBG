"""HondaDiag BG — входна точка.

Стартиране от изходния код:   python app.py
Самопроверка без прозорец:    HondaDiagBG.exe --selftest C:\\temp\\selftest.txt
Изграждане на exe:            python build.py   (виж README.md)
"""
from __future__ import annotations

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def run_selftest(out_path: str) -> int:
    """Проверка на ядрото и вградените данни с демо симулатора (без графичен интерфейс)."""
    lines: list[str] = []
    ok = True

    def check(name: str, cond: bool, extra: str = "") -> None:
        nonlocal ok
        lines.append(("OK   " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))
        if not cond:
            ok = False

    try:
        from hd import __version__
        from hd.dtc_lookup import lookup_dtc
        from hd.report import build_report, render_html, render_text
        from hd.service import Backend

        lines.append(f"HondaDiag BG {__version__} — самопроверка ({'frozen' if getattr(sys, 'frozen', False) else 'source'})")
        desc, src = lookup_dtc("P0171")
        check("вградени SAE описания", src == "SAE" and bool(desc), str(desc))
        desc, src = lookup_dtc("C0031", 0x14, ["CANABS"])
        check("вградени Honda описания", src == "Honda" and "Left Front" in (desc or ""), str(desc))

        b = Backend()
        b.log_cb = lambda _line: None
        b.connect("sim")
        check("демо връзка", b.connected, b.description)
        check("VIN", b.vin == "1HGCM82633A004352", str(b.vin))
        rpm = b.read_pid(0x0C)
        check("живи данни (RPM)", isinstance(rpm, (int, float)) and rpm > 500, str(rpm))
        dt = b.read_dtcs_obd()
        check("OBD кодове", "P0171" in dt["stored"], str(dt["stored"]))
        ff = b.read_freeze_frame()
        check("freeze frame", bool(ff) and ff["dtc"] == "P0171")
        mods = b.honda_scan()
        check("Honda модули (29-битов CAN)", len(mods) == 5, ", ".join(f"0x{m.address:02X} {m.title}" for m in mods))
        live = b.honda_read_pgfi()
        check("Honda PGM-FI живи данни", (live.get("NE") or 0) > 500, f"NE={live.get('NE')} ECT={live.get('ECT')}")
        b.honda_identify(mods[0])
        data = build_report(b)
        html_out = render_html(data)
        txt = render_text(data)
        check("отчет HTML/TXT", "C0031-14" in html_out and "0x28" in txt, f"{len(html_out)}/{len(txt)} знака")
        b.disconnect(quiet=True)
    except Exception as exc:  # noqa: BLE001
        import traceback
        ok = False
        lines.append("EXCEPTION: " + repr(exc))
        lines.append(traceback.format_exc())
    lines.append("RESULT: " + ("PASS" if ok else "FAIL"))
    try:
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    except Exception:  # noqa: BLE001
        pass
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        raise SystemExit(run_selftest(sys.argv[2]))
    from hd.ui.app import main
    main()
