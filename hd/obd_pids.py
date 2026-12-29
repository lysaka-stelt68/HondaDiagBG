"""Стандартни OBD-II режим 01 параметри (PID) с български имена и декодиране.

Формулите са по SAE J1979. Всяка стойност е или число (за графика), или текст.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Union

from .protocols import decode_fuel_system

Value = Union[float, str]


@dataclass(frozen=True)
class Pid:
    pid: int
    key: str
    name: str
    unit: str
    category: str
    nbytes: int
    decoder: Callable[[bytes], Value]
    default: bool = False
    chartable: bool = True


def _lam(hi: int, lo: int) -> float:
    return ((hi << 8) | lo) * 2.0 / 65536.0


CAT_ENGINE = "Двигател"
CAT_MIX = "Горивна смес и изгорели газове"
CAT_OTHER = "Други"


def _num(v: float, nd: int = 2) -> float:
    return round(float(v), nd)


PIDS: dict[int, Pid] = {}


def _add(pid: int, key: str, name: str, unit: str, category: str, nbytes: int,
         fn: Callable[[bytes], Value], default: bool = False, chartable: bool = True) -> None:
    PIDS[pid] = Pid(pid, key, name, unit, category, nbytes, fn, default, chartable)


# --- Двигател ---------------------------------------------------------------
_add(0x04, "load", "Натоварване на двигателя", "%", CAT_ENGINE, 1, lambda d: _num(d[0] * 100 / 255, 1), True)
_add(0x05, "ect", "Температура на охлаждащата течност", "°C", CAT_ENGINE, 1, lambda d: float(d[0] - 40), True)
_add(0x0A, "fuel_press", "Налягане на горивото (ниско)", "кПа", CAT_ENGINE, 1, lambda d: float(d[0] * 3))
_add(0x0B, "map", "Налягане в смукателния колектор (MAP)", "кПа", CAT_ENGINE, 1, lambda d: float(d[0]), True)
_add(0x0C, "rpm", "Обороти на двигателя", "об/мин", CAT_ENGINE, 2, lambda d: _num(((d[0] << 8) | d[1]) / 4.0, 0), True)
_add(0x0D, "speed", "Скорост на автомобила", "км/ч", CAT_ENGINE, 1, lambda d: float(d[0]), True)
_add(0x0E, "advance", "Ъгъл на изпреварване на запалването", "°", CAT_ENGINE, 1, lambda d: _num(d[0] / 2 - 64, 1), True)
_add(0x0F, "iat", "Температура на входящия въздух", "°C", CAT_ENGINE, 1, lambda d: float(d[0] - 40), True)
_add(0x10, "maf", "Въздушен поток (MAF)", "г/с", CAT_ENGINE, 2, lambda d: _num(((d[0] << 8) | d[1]) / 100.0, 2), True)
_add(0x11, "tps", "Позиция на дросела", "%", CAT_ENGINE, 1, lambda d: _num(d[0] * 100 / 255, 1), True)
_add(0x1F, "runtime", "Време от стартиране на двигателя", "s", CAT_ENGINE, 2, lambda d: float((d[0] << 8) | d[1]))
_add(0x21, "mil_dist", "Изминато разстояние с включен MIL", "км", CAT_ENGINE, 2, lambda d: float((d[0] << 8) | d[1]))
_add(0x22, "rail_vac", "Налягане в релсата (спрямо вакуум)", "кПа", CAT_ENGINE, 2, lambda d: _num(((d[0] << 8) | d[1]) * 0.079, 1))
_add(0x23, "rail_kpa", "Налягане в релсата", "кПа", CAT_ENGINE, 2, lambda d: float(((d[0] << 8) | d[1]) * 10), True)
_add(0x2C, "egr_cmd", "Зададено отваряне на EGR", "%", CAT_ENGINE, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0x2D, "egr_err", "Грешка на EGR", "%", CAT_ENGINE, 1, lambda d: _num((d[0] - 128) * 100 / 128, 1))
_add(0x2E, "evap_purge", "Зададено продухване на EVAP", "%", CAT_ENGINE, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0x30, "warmups", "Загрявания след изчистване на кодовете", "", CAT_ENGINE, 1, lambda d: float(d[0]))
_add(0x31, "clr_dist", "Изминато разстояние след изчистване на кодовете", "км", CAT_ENGINE, 2, lambda d: float((d[0] << 8) | d[1]))
_add(0x33, "baro", "Барометрично налягане", "кПа", CAT_ENGINE, 1, lambda d: float(d[0]))
_add(0x3C, "cat_b1s1", "Температура на катализатора (банка 1, сензор 1)", "°C", CAT_ENGINE, 2, lambda d: _num(((d[0] << 8) | d[1]) / 10.0 - 40, 1))
_add(0x3D, "cat_b2s1", "Температура на катализатора (банка 2, сензор 1)", "°C", CAT_ENGINE, 2, lambda d: _num(((d[0] << 8) | d[1]) / 10.0 - 40, 1))
_add(0x3E, "cat_b1s2", "Температура на катализатора (банка 1, сензор 2)", "°C", CAT_ENGINE, 2, lambda d: _num(((d[0] << 8) | d[1]) / 10.0 - 40, 1))
_add(0x3F, "cat_b2s2", "Температура на катализатора (банка 2, сензор 2)", "°C", CAT_ENGINE, 2, lambda d: _num(((d[0] << 8) | d[1]) / 10.0 - 40, 1))
_add(0x42, "voltage", "Напрежение на акумулатора (ECU)", "V", CAT_ENGINE, 2, lambda d: _num(((d[0] << 8) | d[1]) / 1000.0, 2), True)
_add(0x43, "abs_load", "Абсолютно натоварване", "%", CAT_ENGINE, 2, lambda d: _num(((d[0] << 8) | d[1]) * 100 / 255, 1))
_add(0x44, "cmd_afr", "Зададено съотношение въздух/гориво (λ)", "λ", CAT_ENGINE, 2, lambda d: _num(_lam(d[0], d[1]), 3))
_add(0x45, "rel_tps", "Относителна позиция на дросела", "%", CAT_ENGINE, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0x46, "ambient", "Температура на околната среда", "°C", CAT_ENGINE, 1, lambda d: float(d[0] - 40))
_add(0x47, "tps_b", "Позиция на дросела B", "%", CAT_ENGINE, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0x48, "tps_c", "Позиция на дросела C", "%", CAT_ENGINE, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0x49, "tps_d", "Позиция на дросела D", "%", CAT_ENGINE, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0x4A, "tps_e", "Позиция на дросела E", "%", CAT_ENGINE, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0x4B, "pedal_d", "Позиция на педала D", "%", CAT_ENGINE, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0x4C, "pedal_e", "Позиция на педала E", "%", CAT_ENGINE, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0x4D, "pedal_f", "Позиция на педала F", "%", CAT_ENGINE, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0x4E, "thr_act", "Зададено положение на дроселовата клапа", "%", CAT_ENGINE, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0x4F, "mil_time", "Време с включен MIL", "мин", CAT_ENGINE, 2, lambda d: float((d[0] << 8) | d[1]))
_add(0x50, "clr_time", "Време след изчистване на кодовете", "мин", CAT_ENGINE, 2, lambda d: float((d[0] << 8) | d[1]))
_add(0x5C, "oil_temp", "Температура на двигателното масло", "°C", CAT_ENGINE, 1, lambda d: float(d[0] - 40))
_add(0x5D, "inj_timing", "Ъгъл на впръскване", "°", CAT_ENGINE, 2, lambda d: _num(((d[0] << 8) | d[1]) / 128.0 - 210, 2))
_add(0x5E, "fuel_rate", "Разход на гориво", "л/ч", CAT_ENGINE, 2, lambda d: _num(((d[0] << 8) | d[1]) / 20.0, 2))
_add(0x61, "dem_torque", "Зададен въртящ момент (шофьор)", "%", CAT_ENGINE, 1, lambda d: float(d[0] - 125))
_add(0x62, "act_torque", "Действителен въртящ момент", "%", CAT_ENGINE, 1, lambda d: float(d[0] - 125))
_add(0x63, "ref_torque", "Референтен въртящ момент", "Нм", CAT_ENGINE, 2, lambda d: float((d[0] << 8) | d[1]))

# --- Горивна смес / ламбда сонди ---------------------------------------------
_add(0x03, "fuel_sys", "Състояние на горивната система", "", CAT_MIX, 2,
     lambda d: decode_fuel_system(d[0], d[1]), chartable=False)
_add(0x12, "sec_air", "Система за вторичен въздух", "", CAT_MIX, 1,
     lambda d: {1: "Подаване нагоре по потока", 2: "Подаване надолу по потока",
                4: "Извън двигателя / тестово оборудване", 8: "Изключена"}.get(d[0], "Не е налично"),
     chartable=False)
_add(0x13, "o2_present", "Налични ламбда сонди (банка 1)", "", CAT_MIX, 1,
     lambda d: ("сензори: " + ", ".join(str(i + 1) for i in range(4) if d[0] & (1 << i))) if d[0] & 0x0F else "няма",
     chartable=False)
_add(0x06, "stft1", "Кратка корекция на горивото, банка 1", "%", CAT_MIX, 1, lambda d: _num((d[0] - 128) * 100 / 128, 1), True)
_add(0x07, "ltft1", "Дълга корекция на горивото, банка 1", "%", CAT_MIX, 1, lambda d: _num((d[0] - 128) * 100 / 128, 1), True)
_add(0x08, "stft2", "Кратка корекция на горивото, банка 2", "%", CAT_MIX, 1, lambda d: _num((d[0] - 128) * 100 / 128, 1))
_add(0x09, "ltft2", "Дълга корекция на горивото, банка 2", "%", CAT_MIX, 1, lambda d: _num((d[0] - 128) * 100 / 128, 1))

_O2_NAMES = ["сензор 1", "сензор 2", "сензор 3", "сензор 4"]
for _i, _pid in enumerate(range(0x14, 0x1C)):
    _b = "банка 1" if _i < 4 else "банка 2"
    _s = _O2_NAMES[_i % 4]
    _add(_pid, f"o2_{_pid:02x}", f"Ламбда сонда ({_b}, {_s})", "V", CAT_MIX, 2,
         (lambda d: _num(d[0] / 200.0, 3)), False)
for _i, _pid in enumerate(range(0x24, 0x2C)):
    _b = "банка 1" if _i < 4 else "банка 2"
    _s = _O2_NAMES[_i % 4]
    _add(_pid, f"wr_{_pid:02x}", f"Широколентова ламбда ({_b}, {_s})", "λ", CAT_MIX, 2,
         (lambda d: _num(_lam(d[0], d[1]), 3)), False)
for _i, _pid in enumerate(range(0x34, 0x3C)):
    _b = "банка 1" if _i < 4 else "банка 2"
    _s = _O2_NAMES[_i % 4]
    _add(_pid, f"wr_{_pid:02x}", f"Широколентова ламбда ({_b}, {_s})", "λ", CAT_MIX, 2,
         (lambda d: _num(_lam(d[0], d[1]), 3)), False)

# --- Други -------------------------------------------------------------------
_add(0x1C, "obd_std", "Стандарт на OBD", "", CAT_OTHER, 1, lambda d: _OBD_STD.get(d[0], f"Неизвестен ({d[0]:#04x})"), chartable=False)
_add(0x1E, "aux_input", "Спомагателен вход (PTO)", "", CAT_OTHER, 1, lambda d: "Активен" if d[0] & 1 else "Неактивен", chartable=False)
_add(0x2F, "fuel_level", "Ниво на горивото", "%", CAT_OTHER, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0x32, "evap_vp", "Налягане на парите в резервоара", "Pa", CAT_OTHER, 2, lambda d: float(_s16(d[0], d[1]) / 4.0))
_add(0x51, "fuel_type", "Тип гориво", "", CAT_OTHER, 1, lambda d: _FUEL_TYPES.get(d[0], f"Неизвестен ({d[0]})"), chartable=False)
_add(0x52, "ethanol", "Съдържание на етанол", "%", CAT_OTHER, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0x53, "evap_abs", "Абсолютно налягане в изпарителната система", "кПа", CAT_OTHER, 2, lambda d: _num(((d[0] << 8) | d[1]) / 200.0, 2))
_add(0x59, "rail_abs", "Абсолютно налягане в релсата", "кПа", CAT_OTHER, 2, lambda d: float(((d[0] << 8) | d[1]) * 10))
_add(0x5A, "rel_pedal", "Относителна позиция на педала", "%", CAT_OTHER, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0x5B, "hybrid_life", "Остатъчен ресурс на хибридната батерия", "%", CAT_OTHER, 1, lambda d: _num(d[0] * 100 / 255, 1))
_add(0xA6, "odometer", "Одометър", "км", CAT_OTHER, 4, lambda d: _num(((d[0] << 24) | (d[1] << 16) | (d[2] << 8) | d[3]) / 10.0, 1))


def _s16(a: int, b: int) -> int:
    v = (a << 8) | b
    return v - 65536 if v & 0x8000 else v


_OBD_STD = {
    1: "OBD-II (CARB)", 2: "OBD (EPA)", 3: "OBD и OBD-II", 4: "OBD-I", 5: "Без OBD",
    6: "EOBD (Европа)", 7: "EOBD и OBD-II", 8: "EOBD и OBD", 9: "EOBD, OBD и OBD-II",
    10: "JOBD (Япония)", 11: "JOBD и OBD-II", 12: "JOBD и EOBD", 13: "JOBD, EOBD и OBD-II",
    17: "EOBD двигател с компресионно запалване", 18: "EOBD и OBD-II, дизел",
    19: "EOBD и OBD, дизел", 20: "EOBD, OBD и OBD-II, дизел", 21: "JOBD и EOBD, дизел",
    28: "OBD-II двигател с компресионно запалване", 29: "OBD и OBD-II, дизел",
    30: "OBD и OBD-II, дизел", 31: "EOBD, OBD и OBD-II, дизел",
}

_FUEL_TYPES = {
    0: "Не е налично", 1: "Бензин", 2: "Метанол", 3: "Етанол", 4: "Дизел", 5: "LPG",
    6: "CNG", 7: "Пропан", 8: "Електричество", 9: "Бифюел (бензин)", 10: "Бифюел (метанол)",
    11: "Бифюел (етанол)", 12: "Бифюел (LPG)", 13: "Бифюел (CNG)", 14: "Бифюел (пропан)",
    15: "Бифюел (електричество/бензин)", 16: "Бифюел (електричество/метанол)",
    17: "Бифюел (електричество/етанол)", 18: "Бифюел (електричество/LPG)",
    19: "Бифюел (електричество/CNG)", 20: "Бифюел (електричество/пропан)",
    21: "Бифюел (електричество/електричество)", 22: "Хибрид (бензин)", 23: "Хибрид (етанол)",
    24: "Хибрид (дизел)", 25: "Хибрид (електричество)", 26: "Хибрид (електричество/бензин)",
}

SUPPORTED_BASE_PIDS = (0x00, 0x20, 0x40, 0x60, 0x80, 0xA0, 0xC0)


def mask_pids(mask_bytes: bytes, base: int) -> list[int]:
    """Разбива 4-байтова маска на поддържани PID-ове над `base` (напр. 0x00 -> 0x01..0x20)."""
    if len(mask_bytes) < 4:
        return []
    bits = (mask_bytes[0] << 24) | (mask_bytes[1] << 16) | (mask_bytes[2] << 8) | mask_bytes[3]
    out = []
    for i in range(1, 33):
        if bits & (1 << (32 - i)):
            out.append(base + i)
    return out


def format_value(v: Value, unit: str = "") -> str:
    if isinstance(v, str):
        return v
    a = abs(v)
    if a >= 100 or unit in ("об/мин", "км/ч"):
        return f"{v:.0f}"
    if a >= 10:
        return f"{v:.1f}"
    if unit == "λ":
        return f"{v:.3f}"
    return f"{v:.2f}".rstrip("0").rstrip(".") or "0"
