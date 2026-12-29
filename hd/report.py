"""Генериране на диагностичен отчет (HTML за печат и TXT)."""
from __future__ import annotations

import html
import time

from . import __version__
from .dtc_lookup import lookup_dtc

_KIND_BG = {"confirmed": "Потвърден", "pending": "Чакащ", "stored": "Запомнен", "incomplete": "Непълен"}
_DTC_KIND = {"stored": "Запомнен", "pending": "Чакащ", "permanent": "Постоянен"}


def _value_text(v) -> str:
    from .obd_pids import format_value
    return format_value(v)


def build_report(backend) -> dict:
    """Събира данните от сесията на Backend в речник, удобен за рендиране."""
    data: dict = {
        "generated": time.strftime("%d.%m.%Y %H:%M"),
        "app_version": __version__,
        "vin": backend.vin,
        "vin_info": dict(backend.vin_info or {}),
        "adapter": getattr(backend, "description", ""),
        "ident": backend.ident,
        "protocol": backend.protocol_text,
        "voltage": backend.adapter_voltage,
        "odometer": getattr(backend, "odometer", None),
        "calibration": backend.calibration,
        "monitor": backend.monitor,
        "readiness": backend.readiness,
        "obd_dtcs": [],
        "freeze": None,
        "modules": [],
    }
    for kind, label in (("stored", "Запомнени"), ("pending", "Чакащи"), ("permanent", "Постоянни")):
        for code in (backend.obd_dtcs or {}).get(kind, []):
            desc, src = lookup_dtc(code)
            data["obd_dtcs"].append({"code": code, "kind": _DTC_KIND[kind], "desc": desc or "—", "src": src or ""})
    ff = backend.freeze
    if ff:
        data["freeze"] = {
            "dtc": ff["dtc"],
            "values": [{"name": name, "value": _value_text(val), "unit": unit} for _pid, name, val, unit in ff["values"]],
        }
    for m in backend.modules:
        md = {
            "address": m.address_text, "title": m.title, "mode": "функционален" if m.mode == "functional" else "физически",
            "ident": dict(m.ident or {}), "dtcs": [], "error": m.dtcs_error,
        }
        for d in (m.dtcs or []):
            desc, src = lookup_dtc(d.code, d.failure_type, m.db_systems)
            md["dtcs"].append({"code": d.display, "kind": _KIND_BG.get(d.kind, d.kind), "desc": desc or "—",
                               "src": src or "", "flags": ", ".join(d.flags)})
        data["modules"].append(md)
    return data


def _vehicle_line(d: dict) -> str:
    info = d.get("vin_info") or {}
    parts = [p for p in (info.get("make"), info.get("year"), info.get("region")) if p]
    return " ".join(parts)


# ------------------------------------------------------------------ HTML
def render_html(d: dict) -> str:
    e = html.escape

    def table(headers: list[str], rows: list[list[str]]) -> str:
        if not rows:
            return '<p class="muted">Няма данни.</p>'
        h = "".join(f"<th>{e(x)}</th>" for x in headers)
        body = "".join("<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in r) + "</tr>" for r in rows)
        return f"<table><thead><tr>{h}</tr></thead><tbody>{body}</tbody></table>"

    vehicle_rows = [
        ["VIN", d.get("vin") or "—"],
        ["Автомобил (от VIN)", _vehicle_line(d) or "—"],
        ["Адаптер", f"{d.get('adapter') or '—'} ({d.get('ident') or '—'})"],
        ["Протокол", d.get("protocol") or "—"],
        ["Напрежение (адаптер)", f"{d['voltage']:.1f} V" if d.get("voltage") else "—"],
    ]
    if d.get("odometer") is not None:
        vehicle_rows.append(["Одометър", f"{d['odometer']:.0f} km"])
    cal = d.get("calibration") or {}
    if cal.get("cal_id"):
        vehicle_rows.append(["Калибровъчни ID", ", ".join(cal["cal_id"])])
    if cal.get("cvn"):
        vehicle_rows.append(["CVN", ", ".join(cal["cvn"])])

    # DTC таблица
    dtc_rows = [[x["code"], x["kind"], x["desc"] + (f" [{x['src']}]" if x.get("src") else "")] for x in d.get("obd_dtcs", [])]
    dtc_html = table(["Код", "Тип", "Описание"], dtc_rows)

    # монитори
    mon = d.get("monitor")
    mon_html = '<p class="muted">Няма данни за мониторите.</p>'
    if mon:
        def mon_rows(m: dict) -> list[list[str]]:
            rows = []
            for c in m.get("continuous", []):
                rows.append([c["name"], "Непрекъснат", "Незавършен" if c["incomplete"] else "Завършен"])
            for c in m.get("noncontinuous", []):
                rows.append([c["name"], "Прекъснат", "Незавършен" if c["incomplete"] else "Завършен"])
            return rows
        badge = "ВКЛЮЧЕНА (MIL)" if mon["mil"] else "изключена"
        mon_html = (f"<p><b>Лампа Check Engine:</b> {e(badge)} &nbsp;•&nbsp; <b>Кодове в ECU:</b> {mon['dtc_count']} "
                    f"&nbsp;•&nbsp; <b>Двигател:</b> {e(mon['ignition'])}</p>")
        mon_html += table(["Монитор", "Вид", "Състояние"], mon_rows(mon))
        tc = (d.get("readiness") or {}).get("this_cycle")
        if tc:
            mon_html += "<h3>Монитори в текущия цикъл на шофиране</h3>"
            mon_html += table(["Монитор", "Вид", "Състояние"], mon_rows(tc))

    # freeze frame
    ff = d.get("freeze")
    if ff:
        ff_html = f"<p><b>Код, причинил записа:</b> {e(ff['dtc'])}</p>" + table(
            ["Параметър", "Стойност", "Единица"], [[v["name"], v["value"], v["unit"]] for v in ff["values"]])
    else:
        ff_html = '<p class="muted">Няма записан freeze frame.</p>'

    # модули
    mods_html = ""
    if not d.get("modules"):
        mods_html = '<p class="muted">Модулите не са сканирани (или не са открити).</p>'
    for m in d.get("modules", []):
        mods_html += f'<div class="card"><h3><span class="addr">{e(m["address"])}</span> {e(m["title"])}</h3>'
        if m.get("ident"):
            mods_html += table(["Идентификация", "Стойност"], [[k, v] for k, v in m["ident"].items()])
        if m.get("error"):
            mods_html += f'<p class="warn">Кодовете не можаха да се прочетат: {e(m["error"])}</p>'
        elif m.get("dtcs"):
            mods_html += table(["Код", "Състояние", "Описание"],
                               [[x["code"], x["kind"], x["desc"] + (" [" + x["src"] + "]" if x.get("src") else "")] for x in m["dtcs"]])
        else:
            mods_html += '<p class="ok">Няма записани кодове за неизправности.</p>'
        mods_html += "</div>"

    return f"""<!DOCTYPE html>
<html lang="bg"><head><meta charset="utf-8">
<title>Диагностичен отчет — {e(d.get('vin') or 'Honda')} — {e(d['generated'])}</title>
<style>
  body {{ font-family: "Segoe UI", Arial, sans-serif; color: #1b1f27; margin: 0; background: #f4f5f7; }}
  .wrap {{ max-width: 980px; margin: 24px auto; background: #fff; padding: 32px 40px; border-radius: 10px; box-shadow: 0 2px 14px rgba(0,0,0,.08); }}
  header {{ border-bottom: 4px solid #e11d2e; padding-bottom: 14px; margin-bottom: 22px; }}
  h1 {{ margin: 0; font-size: 26px; }} h1 span {{ color: #e11d2e; }}
  h2 {{ font-size: 19px; margin: 30px 0 10px; padding-bottom: 4px; border-bottom: 1px solid #e3e6ec; }}
  h3 {{ font-size: 16px; margin: 0 0 10px; }}
  .sub {{ color: #5c667a; font-size: 13px; margin-top: 4px; }}
  table {{ border-collapse: collapse; width: 100%; margin: 8px 0 14px; font-size: 14px; }}
  th {{ text-align: left; background: #f0f2f6; padding: 7px 9px; border-bottom: 2px solid #d8dce5; }}
  td {{ padding: 6px 9px; border-bottom: 1px solid #e8ebf0; vertical-align: top; }}
  .muted {{ color: #6b7488; font-style: italic; }}
  .ok {{ color: #157a3a; font-weight: 600; }} .warn {{ color: #b45309; }}
  .card {{ border: 1px solid #e1e5ec; border-radius: 8px; padding: 14px 16px; margin: 12px 0; }}
  .addr {{ font-family: Consolas, monospace; background: #1b1f27; color: #fff; border-radius: 4px; padding: 1px 7px; font-size: 14px; }}
  footer {{ margin-top: 30px; padding-top: 12px; border-top: 1px solid #e3e6ec; color: #6b7488; font-size: 12px; }}
  @media print {{ body {{ background: #fff; }} .wrap {{ box-shadow: none; margin: 0; padding: 0; }} }}
</style></head><body><div class="wrap">
<header><h1>Honda<span>Diag</span> BG — диагностичен отчет</h1>
<div class="sub">Генериран на {e(d['generated'])} • версия {e(d['app_version'])}</div></header>
<h2>Автомобил и връзка</h2>{table(["Параметър", "Стойност"], vehicle_rows)}
<h2>OBD-II кодове за неизправности</h2>{dtc_html}
<h2>Готовност на мониторите</h2>{mon_html}
<h2>Freeze frame (замразени данни)</h2>{ff_html}
<h2>Модули на Honda (29-битов CAN / UDS)</h2>{mods_html}
<footer>Отчетът е информационен. Кодовете не заместват механична диагностика и сервизна документация.
Изчистването на кодовете не отстранява причината за неизправността. Генерирано с HondaDiag BG {e(d['app_version'])}.</footer>
</div></body></html>"""


# ------------------------------------------------------------------ TXT
def render_text(d: dict) -> str:
    L: list[str] = []
    add = L.append
    add("=" * 72)
    add(f"HONDA DIAG BG — ДИАГНОСТИЧЕН ОТЧЕТ (v{d['app_version']})")
    add(f"Генериран: {d['generated']}")
    add("=" * 72)
    add("")
    add("АВТОМОБИЛ И ВРЪЗКА")
    add(f"  VIN:              {d.get('vin') or '—'}")
    add(f"  Автомобил:        {_vehicle_line(d) or '—'}")
    add(f"  Адаптер:          {d.get('adapter') or '—'} ({d.get('ident') or '—'})")
    add(f"  Протокол:         {d.get('protocol') or '—'}")
    add(f"  Напрежение:       {d['voltage']:.1f} V" if d.get("voltage") else "  Напрежение:       —")
    cal = d.get("calibration") or {}
    if cal.get("cal_id"):
        add(f"  Калибровъчни ID:  {', '.join(cal['cal_id'])}")
    if cal.get("cvn"):
        add(f"  CVN:              {', '.join(cal['cvn'])}")
    add("")
    add("OBD-II КОДОВЕ ЗА НЕИЗПРАВНОСТИ")
    if d.get("obd_dtcs"):
        for x in d["obd_dtcs"]:
            add(f"  {x['code']:<6} [{x['kind']:<9}] {x['desc']}")
    else:
        add("  Няма записани кодове.")
    mon = d.get("monitor")
    if mon:
        add("")
        add("ГОТОВНОСТ НА МОНИТОРИТЕ")
        add(f"  Check Engine (MIL): {'ВКЛЮЧЕНА' if mon['mil'] else 'изключена'}; кодове в ECU: {mon['dtc_count']}; двигател: {mon['ignition']}")
        for c in mon.get("continuous", []) + mon.get("noncontinuous", []):
            add(f"  [{'!' if c['incomplete'] else 'x'}] {c['name']}")
    add("")
    add("FREEZE FRAME")
    ff = d.get("freeze")
    if ff:
        add(f"  Код: {ff['dtc']}")
        for v in ff["values"]:
            add(f"  {v['name']:<52} {v['value']:>10} {v['unit']}")
    else:
        add("  Няма записан freeze frame.")
    add("")
    add("МОДУЛИ НА HONDA")
    if not d.get("modules"):
        add("  Модулите не са сканирани (или не са открити).")
    for m in d.get("modules", []):
        add("")
        add(f"  [{m['address']}] {m['title']}  ({m['mode']})")
        for k, v in (m.get("ident") or {}).items():
            add(f"      {k}: {v}")
        if m.get("error"):
            add(f"      Грешка при четене на кодове: {m['error']}")
        elif m.get("dtcs"):
            for x in m["dtcs"]:
                add(f"      {x['code']:<12} [{x['kind']:<10}] {x['desc']}")
        else:
            add("      Няма записани кодове.")
    add("")
    add("-" * 72)
    add("Отчетът е информационен и не замества механична диагностика. Изчистването на кодовете")
    add("не отстранява причината за неизправността.")
    return "\n".join(L)
