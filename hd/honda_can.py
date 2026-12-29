"""Honda CAN (29-bit) адресация и разпознаване на модулите по DID правила.

Адресите и правилата идват от huhwhatbruh/HondaDiagnosticSuite (hondascan.db, GPL-3.0):
  * заявка към модул addr: 0x18DA00F1 | (addr << 8)   (напр. 0x0E -> 0x18DA0EF1)
  * отговор от модула:      0x18DAF100 | addr           (напр. 0x0E -> 0x18DAF10E)
  * функционално събуждане: 0x18DBEFF1 (TesterPresent 3E 00)
  * функционален OBD:       0x18DB33F1
"""
from __future__ import annotations

import re
from typing import Callable

from .data.honda_can_rules import ALL_KNOWN_ADDRESSES, CAN_RULES

FUNCTIONAL_ID = 0x18DBEFF1
OBD_FUNCTIONAL_ID = 0x18DB33F1
DEFAULT_PRIORITY = 0x18

# DIDs, използвани при „хлабавото“ идентифициране (ISO 14229 + Honda технологични DIDs)
IDENT_DIDS: list[tuple[int, str]] = [
    (0xF190, "VIN"),
    (0xF187, "Номер на част (part number)"),
    (0xF188, "Софтуерна версия"),
    (0xF189, "Софтуерна версия (supplier)"),
    (0xF18A, "Доставчик / система"),
    (0xF18B, "Дата на производство"),
    (0xF191, "Хардуерна версия"),
    (0xF193, "Сериен номер"),
    (0xF195, "Софтуерна версия (ECU)"),
]


def tx_id(addr: int) -> int:
    return 0x18DA00F1 | ((addr & 0xFF) << 8)


def rx_id(addr: int) -> int:
    return 0x18DAF100 | (addr & 0xFF)


def reply_to(rx: int) -> int:
    """0x18DAF10E -> 0x18DA0EF1 (адресът за flow control към ECU, което отговаря)."""
    return (rx & 0xFFFF0000) | ((rx & 0xFF) << 8) | ((rx >> 8) & 0xFF)


_TERM_DID = re.compile(r"did:([0-9A-Fa-f]{4})=(ok|noreply)(?:\(flag=0x([0-9a-fA-F]+)\))?$")
_TERM_L8 = re.compile(r"l_8\s*(==|!=|<=|>=|<|>)\s*(-?\d+)$")


def rule_tokens(rule: str) -> list[str]:
    return [t.strip() for t in rule.split("&") if t.strip()]


def rule_dids(rule: str) -> list[int]:
    out = []
    for t in rule_tokens(rule):
        m = _TERM_DID.match(t)
        if m:
            out.append(int(m.group(1), 16))
    return out


def match_rule(rule: str, comms_ok: bool, probe: Callable[[int], bytes | None]) -> bool:
    """Проверява едно правило. probe(did) -> данните след ехото (62 XX XX) или None при отказ/липса."""
    last: int | None = None
    for t in rule_tokens(rule):
        if t == "always":
            continue
        if t == "comms_ok":
            if not comms_ok:
                return False
            continue
        if t == "comms_failed":
            return False
        m = _TERM_DID.match(t)
        if m:
            did = int(m.group(1), 16)
            want = m.group(2) == "ok"
            flag = int(m.group(3), 16) if m.group(3) else None
            val = probe(did)
            if (val is not None) != want:
                return False
            if val:
                if flag is not None and (flag & 0x400000):
                    last = val[0]
                else:
                    last = int.from_bytes(val[:4], "big")
            continue
        m = _TERM_L8.match(t)
        if m:
            if last is None:
                return False
            op, n = m.group(1), int(m.group(2))
            ok = {"==": last == n, "!=": last != n, "<=": last <= n, ">=": last >= n,
                  "<": last < n, ">": last > n}[op]
            if not ok:
                return False
            continue
        return False
    return True


def identify(addr: int, probe: Callable[[int], bytes | None]) -> list[tuple[str, str]]:
    """Връща списък (system_type, hint) за отговарящите правила на адреса."""
    hits: list[tuple[str, str]] = []
    for stype, rule, hint in CAN_RULES.get(addr, []):
        if match_rule(rule, True, probe):
            hits.append((stype, hint))
    return hits


def probe_dids_for_address(addr: int) -> list[int]:
    """Всички DID, които правилата на адреса изискват (в реда на срещане, без дубли)."""
    out: list[int] = []
    for _stype, rule, _hint in CAN_RULES.get(addr, []):
        for did in rule_dids(rule):
            if did not in out:
                out.append(did)
    return out


def known_addresses() -> list[int]:
    return list(ALL_KNOWN_ADDRESSES)
