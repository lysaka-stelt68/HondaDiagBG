"""Honda PGM-FI разширени живи данни (DID 0x2610, 54 байта).

Определенията на сигналите и преобразуванията са от базата на huhwhatbruh/HondaDiagnosticSuite
(can_signal_parts / converters, GPL-3.0; данните произхождат от Honda HDS).
Всяко значение е изчислено по формулата на Honda за съответния байт(ове).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

PGMFI_DID = 0x2610
PGMFI_DID_LEN = 54


@dataclass(frozen=True)
class PgfiSignal:
    key: str
    name: str
    unit: str
    decoder: Callable[[bytes], float]
    default: bool = False


def _u16(d: bytes, i: int) -> int:
    return (d[i] << 8) | d[i + 1]


SIGNALS: list[PgfiSignal] = [
    PgfiSignal("NE", "Обороти на двигателя (Honda)", "об/мин", lambda d: round(_u16(d, 6) * 0.25, 0), True),
    PgfiSignal("ABSTH", "Позиция на дросела (Honda)", "%", lambda d: round(d[8] * 100 / 255, 1), True),
    PgfiSignal("ECT", "Температура на охлаждащата течност (Honda)", "°C", lambda d: float(d[11] - 40), True),
    PgfiSignal("IAT", "Температура на входящия въздух (Honda)", "°C", lambda d: float(d[13] - 40), True),
    PgfiSignal("MAP", "Налягане в смукателния колектор (Honda)", "кПа", lambda d: float(d[15]), True),
    PgfiSignal("BARO", "Барометрично налягане (Honda)", "кПа", lambda d: float(d[17]), False),
    PgfiSignal("VSP", "Скорост на автомобила (Honda)", "км/ч", lambda d: float(d[18]), True),
    PgfiSignal("CLV", "Изчислено натоварване (CLV)", "%", lambda d: round(d[19] * 100 / 255, 1), False),
    PgfiSignal("IG", "Ъгъл на запалване (Honda)", "°", lambda d: round(d[21] * 0.5 - 64, 1), True),
    PgfiSignal("VB", "Напрежение на акумулатора (Honda)", "V", lambda d: round(d[22] * 0.1, 1), False),
    PgfiSignal("TOUT", "Време на впръскване", "мс", lambda d: round(_u16(d, 24) * 0.004, 2), False),
    PgfiSignal("ICMD", "Команда към стъпков мотор (IAC)", "%", lambda d: round(d[30] * 100 / 255, 1), False),
    PgfiSignal("GAIR", "Въздушен поток MAF (Honda)", "г/с", lambda d: round(_u16(d, 34) * 0.01, 2), True),
    PgfiSignal("IGSP", "Ъгъл на запалване (изпускателна страна)", "°", lambda d: round(d[36] * 0.5 - 64, 1), False),
    PgfiSignal("ECT2A", "Температура на охлаждащата течност 2", "°C", lambda d: float(d[38] - 40), False),
    PgfiSignal("IAT2", "Температура на входящия въздух 2", "°C", lambda d: float(d[42] - 40), False),
    PgfiSignal("EOPSPHY", "Налягане на маслото (рокер)", "кПа", lambda d: float(d[44]), False),
    PgfiSignal("VBHR", "Напрежение на акумулатора (висока точност)", "V", lambda d: round(_u16(d, 46) * 0.0025, 2), False),
]

BY_KEY: dict[str, PgfiSignal] = {s.key: s for s in SIGNALS}


def decode_pgfi(data: bytes) -> dict[str, float | None]:
    """data = 54-те байта след '62 26 10'. Връща {key: стойност или None}."""
    out: dict[str, float | None] = {}
    for sig in SIGNALS:
        try:
            out[sig.key] = float(sig.decoder(data))
        except Exception:
            out[sig.key] = None
    return out
