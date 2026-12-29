"""Описания на кодове за неизправности: Honda (от hondascan.db) + стандартни SAE кодове."""
from __future__ import annotations

import gzip
import json
import os

from .data.obd_dtc import OBD_DTC

_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

# system_type (от правилата на Honda CAN) -> системно име в базата с кодове
SYSTEM_TO_DB = {
    "PGM-FI": "CANFI", "DIESEL": "CANDIE", "CVT": "CANCVT", "EAT": "CANEAT", "DCT": "DCT",
    "i-SHIFT": "i-SHIFT", "EVPS": "CANEVPS", "CANEVPS2": "CANEVPS2", "HONDA ABS": "CANABS",
    "EPS": "CANEPS", "SRS": "CANSRS", "METER": "CAN_METER", "ACM": "ACM", "TPMS": "CAN_TPMS",
    "EPB": "CANEPB", "E-DPS": "E-DPS", "SH-AWD": "CANSH-AWD", "CANSH-AWD": "CANSH-AWD",
    "IDAS": "IDAS", "IHCC": "CAN_ACC", "FCM": "FCM", "CTBA": "CTBA", "CANGW": "CANGW",
    "CANGWB": "CANGWB", "SBW": "CANSBW", "AVAS": "AVAS", "HUD": "HUD", "ISC": "ISC",
    "BBC": "BBC", "PSR": "CANPSR", "ESB": "ESB", "EPT_L": "EPT_L", "EPT_R": "EPT_R",
    "FCMOT": "FCMOT", "MVCS": "CANMVCPA", "RTC": "RTC", "ARC": "ARC",
}

# Приятелски имена на системите на български.
SYSTEM_BG = {
    "PGM-FI": "Двигател (PGM-FI)",
    "DIESEL": "Дизелов двигател",
    "CVT": "CVT трансмисия",
    "EAT": "Автоматична кутия (EAT)",
    "DCT": "DCT кутия",
    "i-SHIFT": "i-SHIFT кутия",
    "EVPS": "Ел. серво-помпа на волана (EVPS)",
    "CANEVPS2": "Ел. серво-помпа на волана (EVPS2)",
    "HONDA ABS": "ABS / VSA",
    "EPS": "Електрически усилвател на волана (EPS)",
    "SRS": "Въздушни възглавници (SRS)",
    "METER": "Табло с прибори (METER)",
    "ACM": "Аудио модул (ACM)",
    "TPMS": "Налягане в гумите (TPMS)",
    "EPB": "Електрическа ръчна спирачка (EPB)",
    "E-DPS": "Задвижване 4x4 (E-DPS)",
    "SH-AWD": "SH-AWD задвижване",
    "IDAS": "Асистент за шофиране (IDAS)",
    "IHCC": "Адаптивен круиз контрол (ACC/IHCC)",
    "FCM": "Система за предотвратяване на сблъсък (FCM)",
    "CTBA": "Спиране при градски условия (CTBA)",
    "CANGW": "CAN шлюз (CANGW)",
    "CANGWB": "CAN шлюз (CANGWB)",
    "SBW": "Shift-by-wire (SBW)",
    "AVAS": "Звук на електромобил (AVAS)",
    "HUD": "Head-up дисплей (HUD)",
    "ISC": "Интелигентна система за зареждане (ISC)",
    "BBC": "EDLC / BBC модул",
    "PSR": "Модул за паркиране (PSR)",
    "ESB": "Електрическа спирачка (ESB)",
    "EPT_L": "Ел. задвижване ляво (EPT_L)",
    "EPT_R": "Ел. задвижване дясно (EPT_R)",
    "FCMOT": "Мотор на FCM (FCMOT)",
    "MVCS": "Камера за задно виждане (MVCS)",
    "RTC": "Контролер на покрива (RTC)",
    "ARC": "Адаптивно окачване (ARC)",
    "AIMA": "Хибриден/електрически модул (IMA)",
    "EVBAT": "Високоволтова батерия",
    "EVMOT": "Електромотор",
    "HEVBAT": "Хибридна батерия",
    "HEVMOT_TRC": "Хибриден мотор/тракция",
    "FC": "Горивна клетка",
    "MGECU": "Мотор-генератор (MGECU)",
    "TMU-L": "Задвижване (ляв мотор)",
    "TMU-R": "Задвижване (десен мотор)",
}

_FALLBACK_SYSTEM_DB = {
    "METER": "METER", "CAN_METER": "CAN_METER",
}


def system_bg(system_type: str, fallback: str = "") -> str:
    if system_type in SYSTEM_BG:
        return SYSTEM_BG[system_type]
    key = system_type.strip()
    if key in _DISPLAY:
        return _DISPLAY[key]
    return fallback or system_type


def _load() -> tuple[dict, dict]:
    global _HONDA, _DISPLAY, _LOADED
    if not _LOADED:
        with gzip.open(os.path.join(_DATA_DIR, "honda_dtc.json.gz"), "rt", encoding="utf-8") as fh:
            _HONDA = json.load(fh)
        with open(os.path.join(_DATA_DIR, "honda_systems.json"), encoding="utf-8") as fh:
            _DISPLAY = json.load(fh)
        _LOADED = True
    return _HONDA, _DISPLAY


_HONDA: dict = {}
_DISPLAY: dict = {}
_LOADED = False
# зареждаме при импорт - файловете са малки (≈90 KB gzip)
_load()


def db_systems_for_types(system_types: list[str]) -> list[str]:
    out: list[str] = []
    for st in system_types:
        db = SYSTEM_TO_DB.get(st)
        if db and db not in out:
            out.append(db)
    return out


def lookup_dtc(code: str, failure_type: int | None = None, db_systems: list[str] | None = None) -> tuple[str | None, str | None]:
    """Връща (описание, източник). Източник: 'Honda' или 'SAE' или None."""
    code = code.strip().upper()
    if len(code) != 5:
        return None, None
    ft_key = f"{failure_type:02X}" if failure_type is not None else None
    # 1) Honda описание за конкретната система + точен подкод
    if db_systems:
        for sys_name in db_systems:
            bucket = _HONDA.get(sys_name, {}).get(code)
            if bucket:
                if ft_key and ft_key in bucket:
                    return bucket[ft_key], "Honda"
                if "" in bucket:
                    return bucket[""], "Honda"
    # 2) Стандартен SAE код
    sae = OBD_DTC.get(code)
    if sae:
        return sae, "SAE"
    # 3) Honda описание от друга система (по-добре от нищо)
    if failure_type is not None:
        for codes in _HONDA.values():
            bucket = codes.get(code)
            if bucket and ft_key in bucket:
                return bucket[ft_key], "Honda"
    for codes in _HONDA.values():
        bucket = codes.get(code)
        if bucket and "" in bucket:
            return bucket[""], "Honda"
    return None, None


def system_display(system_type: str) -> str:
    return system_bg(system_type)
