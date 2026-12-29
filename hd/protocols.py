"""Разбор на отговорите от ELM327: CAN кадри, ISO-TP, OBD-II и UDS кодове."""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Frame:
    """Едно диагностично съобщение (след сглобяване на ISO-TP)."""
    header: int | None
    data: bytes


# Служебни съобщения на ELM327, които не са данни.
_ELM_ERRORS = (
    "NO DATA", "CAN ERROR", "UNABLE TO CONNECT", "BUS INIT", "SEARCHING", "BUS BUSY",
    "FB ERROR", "DATA ERROR", "BUFFER FULL", "STOPPED", "LV RESET", "ACT ALERT",
    "LP ALERT", "<DATA ERROR", "<RX ERROR", "ERR", "?" , "ATMA", "BUS ERROR",
)


def is_elm_error(line: str) -> str | None:
    up = line.strip().upper()
    if not up:
        return None
    if up == "?" or up == "OK":
        return up
    for key in _ELM_ERRORS:
        if key in up:
            return key
    return None


_HEX_RE = re.compile(r"^[0-9A-Fa-f]+$")


def parse_frames(text: str) -> tuple[list[Frame], list[str]]:
    """Превръща текста от ELM327 в списък от Frame-ове (със сглобен ISO-TP) и списък със съобщения/грешки."""
    frames: list[Frame] = []
    messages: list[str] = []
    assembling: dict[int, dict] = {}
    for raw_line in text.replace("\r", "\n").split("\n"):
        line = raw_line.strip()
        if not line or line == ">":
            continue
        err = is_elm_error(line)
        if err:
            messages.append(err)
            continue
        s = line.replace(" ", "")
        if not _HEX_RE.match(s):
            messages.append(line)
            continue
        header: int | None = None
        payload: bytes
        if len(s) % 2 == 1 and len(s) >= 5:
            # 11-битов заглавен ред (3 hex знака) + байтове
            header = int(s[:3], 16)
            try:
                payload = bytes.fromhex(s[3:])
            except ValueError:
                continue
        elif len(s) % 2 == 0 and len(s) >= 10 and s[:2].upper() == "18":
            # 29-битов заглавен ред (8 hex знака) + байтове
            header = int(s[:8], 16)
            try:
                payload = bytes.fromhex(s[8:])
            except ValueError:
                continue
        else:
            # без заглавен ред (ATH0 / CAF0) - сурови данни
            if len(s) % 2:
                continue
            try:
                payload = bytes.fromhex(s)
            except ValueError:
                continue
            if payload:
                frames.append(Frame(None, payload))
            continue
        if not payload:
            continue
        _iso_tp_feed(header, payload, frames, assembling)
    return frames, messages


def _iso_tp_feed(header: int, payload: bytes, frames: list[Frame], assembling: dict[int, dict]) -> None:
    b0 = payload[0]
    hi = b0 & 0xF0
    if hi == 0x00:  # single frame
        length = b0 & 0x0F
        data = payload[1:1 + length] if length else payload[1:]
        frames.append(Frame(header, bytes(data)))
    elif hi == 0x10:  # first frame
        if len(payload) < 2:
            return
        total = ((b0 & 0x0F) << 8) | payload[1]
        data = payload[2:]
        if len(data) >= total:
            frames.append(Frame(header, bytes(data[:total])))
        else:
            assembling[header] = {"total": total, "data": bytearray(data)}
    elif hi == 0x20:  # consecutive frame
        st = assembling.get(header)
        if not st:
            return
        st["data"].extend(payload[1:])
        if len(st["data"]) >= st["total"]:
            frames.append(Frame(header, bytes(st["data"][:st["total"]])))
            del assembling[header]
    elif hi == 0x30:  # flow control - не е данни
        return
    else:
        # не е ISO-TP (напр. ATH0 без PCI) - приемаме суровите байтове
        frames.append(Frame(header, bytes(payload)))


def group_by_header(frames: list[Frame]) -> dict[int | None, list[bytes]]:
    out: dict[int | None, list[bytes]] = {}
    for f in frames:
        out.setdefault(f.header, []).append(f.data)
    return out


# --- OBD-II кодове -----------------------------------------------------------
_DTC_LETTERS = "PCBU"


def sae_code(b1: int, b2: int) -> str:
    """Два байта -> SAE J2012 код, напр. 0x03 0x01 -> P0301."""
    return f"{_DTC_LETTERS[(b1 >> 6) & 3]}{(b1 >> 4) & 3}{b1 & 0x0F:X}{b2 >> 4:X}{b2 & 0x0F:X}"


def dtc_bytes(code: str) -> bytes:
    """Обратно на sae_code (за тестове и симулатора)."""
    code = code.strip().upper()
    b1 = (_DTC_LETTERS.index(code[0]) << 6) | (int(code[1]) << 4) | int(code[2], 16)
    b2 = (int(code[3], 16) << 4) | int(code[4], 16)
    return bytes([b1, b2])


def parse_obd_dtcs(data: bytes) -> list[str]:
    """Разбира отговор 43/47/4A: двойки байтове, 0x0000 е padding."""
    codes: list[str] = []
    for i in range(0, len(data) - 1, 2):
        b1, b2 = data[i], data[i + 1]
        if b1 == 0 and b2 == 0:
            continue
        codes.append(sae_code(b1, b2))
    return codes


# --- UDS кодове за неизправности --------------------------------------------
STATUS_BIT_NAMES = [
    "Провален тест",
    "Провален в този цикъл",
    "Чакащ (pending)",
    "Потвърден (confirmed)",
    "Тестът не е завършен след изчистване",
    "Провален след последно изчистване",
    "Тестът не е завършен в този цикъл",
    "Заявена лампа (MIL)",
]


@dataclass
class UdsDtc:
    code: str
    failure_type: int
    status: int
    raw: bytes = field(repr=False, default=b"")

    @property
    def display(self) -> str:
        return f"{self.code}-{self.failure_type:02X}"

    @property
    def flags(self) -> list[str]:
        return [STATUS_BIT_NAMES[i] for i in range(8) if self.status >> i & 1]

    @property
    def kind(self) -> str:
        """confirmed / pending / stored / incomplete (както HDS дели списъците)."""
        if self.status & 0x88:
            return "confirmed"
        if self.status & 0x07:
            return "pending"
        if self.status & 0x20:
            return "stored"
        return "incomplete"


def parse_uds_dtc_records(data: bytes) -> list[UdsDtc]:
    out = []
    for i in range(0, len(data) - 3, 4):
        b0, b1, ft, st = data[i], data[i + 1], data[i + 2], data[i + 3]
        if b0 == 0 and b1 == 0 and ft == 0 and st == 0:
            continue
        out.append(UdsDtc(sae_code(b0, b1), ft, st, bytes([b0, b1, ft, st])))
    return out


NRC_NAMES = {
    0x10: "общ отказ",
    0x11: "услугата не се поддържа",
    0x12: "подфункцията не се поддържа",
    0x13: "неправилна дължина на заявката",
    0x14: "отговорът е твърде дълъг",
    0x21: "заето, повторете",
    0x22: "условията не са изпълнени",
    0x24: "грешка при прехвърляне на данни",
    0x31: "заявката е извън обхвата",
    0x33: "достъпът е отказан (нужна е авторизация)",
    0x35: "невалиден ключ",
    0x36: "твърде много опити",
    0x37: "нужно е изчакване",
    0x78: "заявката е приета, чака се отговор",
    0x7E: "подфункцията не се поддържа в тази сесия",
    0x7F: "услугата не се поддържа в тази сесия",
}


def nrc_text(nrc: int) -> str:
    return NRC_NAMES.get(nrc, f"код за отказ 0x{nrc:02X}")


# --- Състояние на мониторите (Mode 01 PID 01 / 41) --------------------------
_CONTINUOUS = [
    # (име, bit в байт C за "поддържан", bit за "незавършен")
    ("Пропуски на запалването", 0x04, 0x40),
    ("Горивна система", 0x02, 0x20),
    ("Компоненти", 0x01, 0x10),
]
_NONCONTINUOUS = [
    # (име, bit в байт D/E, от LSB)
    ("Катализатор", 0x01),
    ("Отопляем катализатор", 0x02),
    ("Изпарителна сист. (EVAP)", 0x04),
    ("Вторичен въздух", 0x08),
    ("Климатичен фреон", 0x10),
    ("Ламбда сонда", 0x20),
    ("Загряване на ламбда сонда", 0x40),
    ("EGR / VVT система", 0x80),
]


def decode_monitor_status(data: bytes) -> dict:
    """data = 4 байта след '41 01' (A, B, C, D)."""
    if len(data) < 4:
        data = data + bytes(4 - len(data))
    a, b, c, d = data[0], data[1], data[2], data[3]
    dtc_count = a & 0x7F
    continuous = []
    for name, sup_bit, inc_bit in _CONTINUOUS:
        supported = bool(c & sup_bit)
        if not supported:
            continue
        continuous.append({"name": name, "supported": True, "incomplete": bool(c & inc_bit)})
    noncont = []
    for name, bit in _NONCONTINUOUS:
        if b & bit:
            noncont.append({"name": name, "supported": True, "incomplete": bool(d & bit)})
    return {
        "mil": bool(a & 0x80),
        "dtc_count": dtc_count,
        "ignition": "дизел" if c & 0x08 else "бензин",
        "continuous": continuous,
        "noncontinuous": noncont,
    }


FUEL_SYSTEM_STATUS = {
    0: "не е налично",
    1: "отворен цикъл (студен двигател)",
    2: "затворен цикъл (обратна връзка)",
    4: "отворен цикъл (натоварване/ускорение)",
    8: "отворен цикъл (при неизправност)",
    16: "затворен цикъл (неизправност в обратната връзка)",
}


def decode_fuel_system(a: int, b: int) -> str:
    def one(x: int) -> str | None:
        for bit, text in ((1, "отворен цикъл"), (2, "затворен цикъл"),
                          (4, "отворен цикъл (натоварване)"),
                          (8, "отворен цикъл (неизправност)"),
                          (16, "затворен цикъл (неизправност)")):
            if x & bit:
                return text
        return None
    parts = [p for p in (one(a), one(b)) if p]
    return " / ".join(parts) if parts else "не е налично"


def extract_vin(payload: bytes) -> str | None:
    """Извлича 17-знаков VIN от данните след '49 02' (може да има 0x00 padding)."""
    if len(payload) < 3:
        return None
    body = payload[3:] if len(payload) >= 5 else payload[2:]
    text = "".join(chr(b) for b in body if 0x20 <= b <= 0x7E)
    m = re.search(r"[A-HJ-NPR-Z0-9]{17}", text.upper())
    if m:
        return m.group(0)
    return None


VIN_YEARS = "ABCDEFGHJKLMNPRSTVWXY123456789"


def decode_vin(vin: str) -> dict:
    """Кратка информация от VIN: производител/регион и година."""
    info: dict[str, str] = {}
    if not vin or len(vin) != 17:
        return info
    wmi = vin[:3].upper()
    honda_wmi = {"1HG", "2HG", "2HK", "5FN", "5J6", "19X", "JHM", "JH2", "JHL", "SHH", "SHS", "JY4", "1HD"}
    acura_wmi = {"19U", "JH4", "5J8", "5FR"}
    if wmi in honda_wmi:
        info["make"] = "Honda"
    elif wmi in acura_wmi:
        info["make"] = "Acura"
    if vin[0] in "12":
        region = "САЩ"
    elif vin[0] in "45":
        region = "САЩ"
    elif vin[0] == "2":
        region = "Канада"
    elif vin[0] == "3":
        region = "Мексико"
    elif vin[0] == "J":
        region = "Япония"
    elif vin[0] == "S":
        region = "Великобритания"
    elif vin[0] == "K":
        region = "Южна Корея"
    elif vin[0] == "W":
        region = "Германия"
    elif vin[0] == "Z":
        region = "Италия"
    else:
        region = f"регион {vin[0]}"
    info["region"] = region
    purpose = {"1": "лек автомобил", "2": "лекотоварен", "3": "лек камион", "4": "камион/автобус",
               "5": "камион/автобус", "6": "камион/автобус", "9": "SUV/пикап"}
    if vin[2] in purpose:
        info["type"] = purpose[vin[2]]
    year_char = vin[9].upper()
    pos = VIN_YEARS.find(year_char)
    if 0 <= pos <= 20:
        year = 1980 + pos
        if year < 1995:  # 30-годишен цикъл: A..E са по-скоро 2010..2014
            year += 30
        info["year"] = str(year)
    elif 21 <= pos <= 29:
        info["year"] = str(2001 + pos - 21)
    return info
