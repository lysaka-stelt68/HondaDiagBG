"""Генерира помощните таблици с данни за HondaDiag BG.

Източници:
  * hondascan.db  (huhwhatbruh/HondaDiagnosticSuite, GPL-3.0) - Honda описания на кодове,
    CAN адреси на модулите и DID правила за разпознаване;
  * obd.codes.DTC (obd-tools/python-OBD, GPL-2.0) - стандартни SAE J2012 описания (P/U кодове).

Употреба:
  python tools/gen_data.py <път до hondascan.db>
"""
from __future__ import annotations

import gzip
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "..", "hd", "data")


def gen_dtc(db_path: str) -> None:
    con = sqlite3.connect(db_path)
    out: dict[str, dict[str, dict[str, str]]] = {}
    rows = con.execute(
        "SELECT system, sae, subcode, description FROM dtc "
        "WHERE sae IS NOT NULL AND sae != '' AND description IS NOT NULL AND description != ''"
    )
    for system, sae, subcode, desc in rows:
        desc = " ".join(str(desc).split())
        if not desc or desc.lower().startswith("do not diagnose"):
            continue
        sae = str(sae).strip().upper()
        if len(sae) != 5:
            continue
        key = "" if not subcode else f"{int(subcode):02X}"
        bucket = out.setdefault(system, {}).setdefault(sae, {})
        if key not in bucket:
            bucket[key] = desc
    serializable = {sys_: {sae: dict(sorted(subs.items())) for sae, subs in sorted(codes.items())}
                    for sys_, codes in sorted(out.items())}
    path = os.path.join(DATA_DIR, "honda_dtc.json.gz")
    with gzip.open(path, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(serializable, fh, ensure_ascii=False, separators=(",", ":"))
    total = sum(len(subs) for codes in out.values() for subs in codes.values())
    print(f"honda_dtc.json.gz: {os.path.getsize(path) / 1024:.0f} KB, {len(out)} системи, {total} описания")

    # display имена от таблицата systems
    display = {name: (disp or name) for name, disp in con.execute("select name, display from systems")}
    path2 = os.path.join(DATA_DIR, "honda_systems.json")
    with open(path2, "w", encoding="utf-8") as fh:
        json.dump(display, fh, ensure_ascii=False, indent=0, sort_keys=True)
    print(f"honda_systems.json: {len(display)} системи")


def gen_can_rules(db_path: str) -> None:
    con = sqlite3.connect(db_path)
    rows = con.execute(
        "SELECT address, system_type, rule, db_system_hint FROM can_addresses "
        "WHERE rule != 'comms_failed' ORDER BY address, rowid"
    ).fetchall()
    grouped: dict[int, list[tuple[str, str, str]]] = {}
    for address, stype, rule, hint in rows:
        grouped.setdefault(int(address), []).append((stype, rule, str(hint or "")))
    lines = [
        '"""Honda CAN 29-bit адреси и DID правила за разпознаване на модулите.',
        "",
        "Генериран от tools/gen_data.py по данни на huhwhatbruh/HondaDiagnosticSuite (GPL-3.0).",
        "Всяко правило: система | условие. Условия: comms_ok, did:XXXX=ok|noreply, l_8 <оп> N.",
        '"""',
        "",
        "CAN_RULES: dict[int, list[tuple[str, str, str]]] = {",
    ]
    for address in sorted(grouped):
        lines.append(f"    0x{address:02X}: [")
        for stype, rule, hint in grouped[address]:
            lines.append(f"        ({stype!r}, {rule!r}, {hint!r}),")
        lines.append("    ],")
    lines.append("}")
    lines.append("")
    lines.append("# Всички адреси, които HDS проверява (вкл. тези само с comms_failed правила).")
    all_addrs = [int(r[0]) for r in con.execute("SELECT DISTINCT address FROM can_addresses ORDER BY address")]
    lines.append("ALL_KNOWN_ADDRESSES: list[int] = [" + ", ".join(f"0x{a:02X}" for a in all_addrs) + "]")
    lines.append("")
    path = os.path.join(DATA_DIR, "honda_can_rules.py")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print(f"honda_can_rules.py: {len(grouped)} адреса с правила, {len(all_addrs)} известни адреса")


def gen_obd_dtc() -> None:
    import obd.codes  # type: ignore

    path = os.path.join(DATA_DIR, "obd_dtc.py")
    lines = [
        '"""Стандартни SAE J2012 описания на кодове (P/U) от obd-tools/python-OBD (GPL-2.0)."""',
        "",
        "OBD_DTC: dict[str, str] = {",
    ]
    for code, desc in sorted(obd.codes.DTC.items()):
        lines.append(f"    {code!r}: {desc!r},")
    lines.append("}")
    lines.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print(f"obd_dtc.py: {len(obd.codes.DTC)} кода")


if __name__ == "__main__":
    db = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.environ.get("TEMP", ""), "hds_ref", "hondascan.db")
    os.makedirs(DATA_DIR, exist_ok=True)
    gen_dtc(db)
    gen_can_rules(db)
    gen_obd_dtc()
