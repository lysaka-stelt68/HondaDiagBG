"""Диагностично ядро: OBD-II (режими 01-0A) и Honda UDS (29-битов CAN) през ELM327.

Всички публични методи са thread-safe (една заключваща ключалка), защото ELM327 е полудуплексен.
"""
from __future__ import annotations

import math
import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Callable

from . import honda_can, obd_pids, pgfi
from .dtc_lookup import db_systems_for_types, lookup_dtc, system_bg
from .elm327 import Elm327Serial, Elm327Wifi, ElmError
from .protocols import (UdsDtc, decode_monitor_status, extract_vin, parse_frames, parse_obd_dtcs,
                        parse_uds_dtc_records, nrc_text, sae_code, decode_vin)
from .simulator import SimElm


class DiagError(Exception):
    """Обща диагностична грешка с текст за потребителя."""


class NotConnected(DiagError):
    pass


class NoResponse(DiagError):
    pass


class NegativeResponse(DiagError):
    def __init__(self, sid: int, nrc: int) -> None:
        self.sid = sid
        self.nrc = nrc
        super().__init__(f"ECU отказа заявката (услуга 0x{sid:02X}): {nrc_text(nrc)} (NRC 0x{nrc:02X})")


class Cancelled(Exception):
    """Операцията е прекъсната от потребителя."""


PROTOCOLS = {
    1: "SAE J1850 PWM (11-битов)",
    2: "SAE J1850 VPW (11-битов)",
    3: "ISO 9141-2 (K-line)",
    4: "ISO 14230-4 KWP2000 (5 baud init)",
    5: "ISO 14230-4 KWP2000 (бърз init)",
    6: "ISO 15765-4 CAN (11-битов, 500 kbit/s)",
    7: "ISO 15765-4 CAN (29-битов, 500 kbit/s)",
    8: "ISO 15765-4 CAN (11-битов, 250 kbit/s)",
    9: "ISO 15765-4 CAN (29-битов, 250 kbit/s)",
    10: "SAE J1939 CAN (29-битов, 250 kbit/s)",
}


@dataclass
class ModuleInfo:
    address: int
    types: list[str] = field(default_factory=list)
    hints: list[str] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    db_systems: list[str] = field(default_factory=list)
    mode: str = "physical"
    dtcs: list[UdsDtc] | None = None
    dtcs_error: str | None = None
    ident: dict[str, str] | None = None

    @property
    def title(self) -> str:
        if self.names:
            return " / ".join(self.names)
        return "Непознат модул"

    @property
    def address_text(self) -> str:
        return f"0x{self.address:02X}"


class Backend:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.transport = None
        self.kind: str | None = None
        self.log_lines: deque[str] = deque(maxlen=2000)
        self.log_cb: Callable[[str], None] | None = None
        self.trace = False
        self._mode: str | None = None
        self.description = ""
        self._reset_session()

    # ------------------------------------------------------------------ лог
    def _reset_session(self) -> None:
        self.ident = ""
        self.protocol_num: int | None = None
        self.protocol_text = ""
        self.adapter_voltage: float | None = None
        self.supported_pids: set[int] = set()
        self.pid_masks: dict[int, bytes] = {}
        self.odometer: float | None = None
        self.vin: str | None = None
        self.vin_info: dict[str, str] = {}
        self.obd_dtcs: dict[str, list[str]] = {"stored": [], "pending": [], "permanent": []}
        self.dtc_notes: list[str] = []
        self.monitor: dict | None = None
        self.this_cycle: dict | None = None
        self.readiness: dict | None = None
        self.freeze: dict | None = None
        self.calibration: dict | None = None
        self.modules: list[ModuleInfo] = []
        self.honda_live: dict[str, float | None] = {}
        self._modes: dict[int, str] = {}
        self._pgfi_addr: int | None = None
        self.hds_fc = False
        self.vehicle_name: str | None = None

    def _log(self, msg: str) -> None:
        line = f"{time.strftime('%H:%M:%S')}  {msg}"
        self.log_lines.append(line)
        cb = self.log_cb
        if cb is not None:
            try:
                cb(line)
            except Exception:  # noqa: BLE001
                pass

    # ------------------------------------------------------------- връзка
    def _raw(self, text: str, timeout: float = 2.0) -> str:
        if self.transport is None:
            raise NotConnected("Няма връзка с адаптера.")
        if self.trace and not text.startswith("ATST"):
            self._log(f"AT → {text}")
        try:
            resp = self.transport.cmd(text, timeout)
        except ElmError as exc:
            raise DiagError(str(exc)) from exc
        if self.trace and not text.startswith("ATST"):
            for ln in (resp.splitlines() or ["(празно)"]):
                self._log(f"AT ← {ln}")
        return resp

    def connect(self, kind: str = "sim", port: str | None = None, host: str | None = None,
                tcp_port: int = 35000, baud: int | None = None) -> None:
        with self.lock:
            self.disconnect(quiet=True)
            self._reset_session()
            self._mode = "init"
            if kind == "sim":
                transport = SimElm()
            elif kind == "serial":
                if not port:
                    raise DiagError("Изберете COM порт на адаптера.")
                transport = Elm327Serial(port, baud)
            elif kind == "wifi":
                transport = Elm327Wifi(host or "192.168.0.10", tcp_port)
            else:
                raise DiagError("Непознат тип връзка.")
            self.transport = transport
            self.kind = kind
            self.description = transport.description
            try:
                self._setup_generic()
            except Exception:
                self.transport = None
                self._mode = None
                try:
                    transport.close()
                except Exception:  # noqa: BLE001
                    pass
                raise
            self._log(f"Свързано: {self.description} | {self.ident} | {self.protocol_text} | поддържани PID: {len(self.supported_pids)}")
            self._read_basics()

    def _read_basics(self) -> None:
        """Най-важните данни веднага след свързване (без да спира, ако нещо не се поддържа)."""
        for fn in (self.read_vin, self.read_status, self.read_calibration):
            try:
                fn()
            except DiagError:
                pass
        try:
            if 0xA6 in self.supported_pids:
                self.odometer = self.read_pid(0xA6, 1.5)
        except DiagError:
            pass

    def disconnect(self, quiet: bool = False) -> None:
        with self.lock:
            tr = self.transport
            self.transport = None
            self._mode = None
            if tr is not None:
                try:
                    if not quiet:
                        try:
                            tr.cmd("ATPC", 1.0)
                        except Exception:  # noqa: BLE001
                            pass
                    tr.close()
                except Exception:  # noqa: BLE001
                    pass
                if not quiet:
                    self._log("Връзката е прекъсната.")

    @property
    def connected(self) -> bool:
        return self.transport is not None

    # ---------------------------------------------------- инициализация ELM
    def _setup_generic(self) -> None:
        self._mode = "init"
        self._raw("ATZ", 3.0)
        for c in ("ATE0", "ATL0", "ATS1", "ATH1", "ATAT1", "ATSP0"):
            self._raw(c, 2.0)
        text = self._raw("0100", 15.0)
        frames, msgs = parse_frames(text)
        first = None
        for f in frames:
            if len(f.data) >= 6 and f.data[0] == 0x41 and f.data[1] == 0x00:
                first = f.data[2:6]
                break
        if first is None:
            detail = ", ".join(dict.fromkeys(msgs)) if msgs else "няма отговор"
            raise DiagError(
                "Автомобилът не отговори на OBD-II заявка (" + detail + ").\n"
                "Проверете: ключът е на контакт (ON), адаптерът е включен в OBD-II буксата, двигателят е в покой или на празен ход."
            )
        ati = [ln.strip() for ln in self._raw("ATI", 2.0).splitlines() if ln.strip() and ln.strip() != "?"]
        self.ident = ati[0] if ati else "ELM327"
        dpn = self._raw("ATDPN", 2.0).strip().splitlines()
        proto: int | None = None
        if dpn:
            last = dpn[-1].strip()
            if last and last[-1] in "0123456789ABCDEF":
                try:
                    proto = int(last[-1], 16)
                except ValueError:
                    proto = None
        self.protocol_num = proto
        self.protocol_text = PROTOCOLS.get(proto, f"протокол {proto}" if proto is not None else "неизвестен")
        self._read_adapter_voltage()
        self._mode = "generic"
        self.supported_pids, self.pid_masks = self._collect_supported(first)

    def _read_adapter_voltage(self) -> float | None:
        try:
            r = self._raw("ATRV", 2.0)
        except DiagError:
            return None
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*V", r.upper())
        if m:
            try:
                self.adapter_voltage = float(m.group(1).replace(",", "."))
            except ValueError:
                pass
        return self.adapter_voltage

    def _collect_supported(self, first_mask: bytes) -> tuple[set[int], dict[int, bytes]]:
        pids: set[int] = set()
        masks: dict[int, bytes] = {}
        base = 0
        mask = bytes(first_mask[:4])
        for _ in range(8):
            if len(mask) < 4:
                break
            masks[base] = mask
            found = obd_pids.mask_pids(mask, base)
            pids.update(p for p in found if p not in obd_pids.SUPPORTED_BASE_PIDS)
            nxt = base + 0x20
            if nxt > 0xE0 or nxt not in found:
                break
            try:
                resp = self._obd_request(bytes([0x01, nxt]), timeout=1.5)
            except DiagError:
                break
            if len(resp) < 6 or resp[1] != nxt:
                break
            base, mask = nxt, bytes(resp[2:6])
        return pids, masks

    def _ensure_generic(self) -> None:
        if self._mode != "generic":
            self._setup_generic()

    def _setup_honda(self) -> None:
        self._mode = "init"
        self._raw("ATZ", 3.0)
        for c in ("ATE0", "ATL0", "ATS1", "ATH1", "ATSP7", "ATCAF1", "ATAT1", "ATCP18"):
            self._raw(c, 2.0)
        self.hds_fc = self._setup_fc()
        self._mode = "honda"
        self._modes = {}

    def _setup_fc(self) -> bool:
        try:
            for c in ("ATFCSH18DA00F1", "ATFCSD300000", "ATFCSM1"):
                if "?" in self._raw(c, 1.0):
                    self._raw("ATFCSM0", 1.0)
                    return False
            return True
        except DiagError:
            return False

    def _ensure_honda(self) -> None:
        if self._mode != "honda":
            self._setup_honda()

    # ------------------------------------------------------------- OBD-II
    def _obd_frames(self, payload: bytes, timeout: float = 1.5):
        self._ensure_generic()
        text = self._raw(payload.hex().upper(), timeout)
        return parse_frames(text)

    def _obd_request(self, payload: bytes, timeout: float = 1.5) -> bytes:
        frames, msgs = self._obd_frames(payload, timeout)
        sid = payload[0]
        neg: NegativeResponse | None = None
        for f in frames:
            d = f.data
            if not d:
                continue
            if d[0] == sid + 0x40:
                return d
            if d[0] == 0x7F and len(d) >= 3 and d[1] == sid:
                neg = NegativeResponse(sid, d[2])
        if neg is not None:
            raise neg
        raise NoResponse("Няма отговор от ECU" + (f" ({', '.join(dict.fromkeys(msgs))})" if msgs else ""))

    def read_pid(self, pid: int, timeout: float = 1.2):
        d = self._obd_request(bytes([0x01, pid & 0xFF]), timeout)
        if len(d) < 2 or d[1] != (pid & 0xFF):
            raise NoResponse(f"Неочакван отговор за PID 0x{pid:02X}")
        p = obd_pids.PIDS.get(pid)
        if p is None:
            raise DiagError(f"PID 0x{pid:02X} не се поддържа от програмата.")
        try:
            return p.decoder(d[2:])
        except Exception as exc:  # noqa: BLE001
            raise DiagError(f"Не мога да декодирам PID 0x{pid:02X}: {exc}") from exc

    def read_status(self) -> dict:
        with self.lock:
            d = self._obd_request(b"\x01\x01")
            if len(d) < 6:
                raise NoResponse("Кратък отговор за състоянието на мониторите.")
            m = decode_monitor_status(d[2:6])
            self.monitor = m
            return m

    def read_this_cycle_status(self) -> dict | None:
        with self.lock:
            try:
                d = self._obd_request(b"\x01\x41", 1.2)
            except DiagError:
                self.this_cycle = None
                return None
            if len(d) < 6:
                return None
            m = decode_monitor_status(d[2:6])
            self.this_cycle = m
            return m

    def read_vin(self, force: bool = False) -> str | None:
        with self.lock:
            if self.vin and not force:
                return self.vin
            frames, msgs = self._obd_frames(b"\x09\x02", 2.5)
            # новите автомобили връщат VIN в едно multi-frame съобщение, по-старите - в няколко
            # отделни съобщения "49 02 <номер> <4 байта>"; събираме данните от всички.
            body = bytearray()
            neg = None
            for f in frames:
                d = f.data
                if len(d) >= 3 and d[0] == 0x49 and d[1] == 0x02:
                    body.extend(d[3:])
                elif d[:1] == b"\x7f" and len(d) >= 3 and d[1] == 0x09:
                    neg = NegativeResponse(0x09, d[2])
            vin = extract_vin(b"\x49\x02\x01" + bytes(body)) if body else None
            if not vin:
                if neg is not None:
                    raise neg
                raise NoResponse("VIN не беше намерен в отговора на ECU"
                                 + (f" ({', '.join(dict.fromkeys(msgs))})" if msgs else "") + ".")
            self.vin = vin
            self.vin_info = decode_vin(vin)
            return vin

    def read_calibration(self) -> dict:
        with self.lock:
            out: dict = {"cal_id": [], "cvn": []}
            try:
                d = self._obd_request(b"\x09\x04", 1.5)
                n = d[2] if len(d) > 2 else 0
                body = d[3:]
                for i in range(min(n, len(body) // 16)):
                    out["cal_id"].append(body[i * 16:(i + 1) * 16].decode("ascii", errors="replace").strip("\x00 "))
            except DiagError:
                pass
            try:
                d = self._obd_request(b"\x09\x06", 1.5)
                n = d[2] if len(d) > 2 else 0
                body = d[3:]
                for i in range(min(n, len(body) // 4)):
                    out["cvn"].append(body[i * 4:(i + 1) * 4].hex().upper())
            except DiagError:
                pass
            self.calibration = out
            return out

    def read_dtcs_obd(self) -> dict:
        with self.lock:
            out: dict = {"stored": [], "pending": [], "permanent": [], "notes": []}
            for mode, key in ((0x03, "stored"), (0x07, "pending"), (0x0A, "permanent")):
                try:
                    d = self._obd_request(bytes([mode]), 1.8)
                except NegativeResponse as exc:
                    out["notes"].append(f"{key}: {exc}")
                    continue
                except NoResponse as exc:
                    if mode == 0x03:
                        raise
                    out["notes"].append(f"{key}: няма отговор")
                    continue
                out[key] = parse_obd_dtcs(d[1:]) if len(d) > 1 else []
            self.obd_dtcs = {k: out[k] for k in ("stored", "pending", "permanent")}
            self.dtc_notes = out["notes"]
            try:
                out["monitor"] = self.read_status()
            except DiagError:
                out["monitor"] = self.monitor
            self._log("OBD-II кодове: " + ", ".join(f"{k}={len(v)}" for k, v in self.obd_dtcs.items()))
            return out

    def clear_dtcs_obd(self) -> None:
        with self.lock:
            d = self._obd_request(b"\x04", 3.0)
            if not d or d[0] != 0x44:
                raise DiagError("ECU не потвърди изчистването на кодовете.")
            self.obd_dtcs = {"stored": [], "pending": [], "permanent": self.obd_dtcs.get("permanent", [])}
            self.freeze = None
            self._log("OBD-II кодовете са изчистени (Mode 04).")
            try:
                self.read_status()
            except DiagError:
                pass

    def read_freeze_frame(self) -> dict | None:
        with self.lock:
            try:
                d = self._obd_request(b"\x02\x02\x00", 1.5)
            except DiagError:
                self.freeze = None
                return None
            if len(d) < 5 or d[1] != 0x02:
                self.freeze = None
                return None
            dtc = sae_code(d[3], d[4])
            vals = []
            for pid in (0x03, 0x04, 0x05, 0x06, 0x07, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x10, 0x11,
                        0x1F, 0x21, 0x23, 0x2F, 0x33, 0x42, 0x43, 0x44, 0x45, 0x46, 0x5C, 0x5E):
                try:
                    r = self._obd_request(bytes([0x02, pid, 0x00]), 0.8)
                except DiagError:
                    continue
                if len(r) < 3 or r[1] != pid or pid not in obd_pids.PIDS:
                    continue
                try:
                    v = obd_pids.PIDS[pid].decoder(r[3:])
                except Exception:  # noqa: BLE001
                    continue
                p = obd_pids.PIDS[pid]
                vals.append((pid, p.name, v, p.unit))
            self.freeze = {"dtc": dtc, "values": vals}
            return self.freeze

    def read_readiness(self) -> dict:
        with self.lock:
            m = self.read_status()
            tc = self.read_this_cycle_status()
            self.readiness = {"monitor": m, "this_cycle": tc}
            return self.readiness

    # ------------------------------------------------------- Honda UDS / CAN
    def _honda_exchange(self, tx: int, rx: int | None, payload: bytes, timeout_s: float = 0.25,
                        broadcast: bool = False):
        self._ensure_honda()
        self._raw(f"ATSH{tx & 0xFFFFFF:06X}", 1.0)
        if broadcast:
            self._raw("ATCF18DAF100", 1.0)
            self._raw("ATCM1FFFFF00", 1.0)
        else:
            r = self._raw(f"ATCRA{rx:08X}", 1.0)
            if "?" in r:
                self._raw(f"ATCF{rx:08X}", 1.0)
                self._raw("ATCM1FFFFFFF", 1.0)
            if self.hds_fc and rx is not None and (rx & 0xFFFFFF00) == 0x18DAF100:
                self._raw(f"ATFCSH{honda_can.reply_to(rx):08X}", 1.0)
        steps = max(1, min(255, int(math.ceil(timeout_s * 1000.0 / 4.0))))
        self._raw(f"ATST{steps:02X}", 1.0)
        text = self._raw(payload.hex().upper(), timeout_s + 2.0)
        frames, msgs = parse_frames(text)
        if not broadcast and rx is not None:
            frames = [f for f in frames if f.header is None or f.header == rx]
        return frames, msgs

    def _honda_uds(self, addr: int, payload: bytes, timeout_s: float = 0.3, mode: str | None = None) -> bytes:
        mode = mode or self._modes.get(addr, "physical")
        if mode == "functional":
            tx, rx = honda_can.OBD_FUNCTIONAL_ID, honda_can.rx_id(addr)
        else:
            tx, rx = honda_can.tx_id(addr), honda_can.rx_id(addr)
        frames, msgs = self._honda_exchange(tx, rx, payload, timeout_s)
        sid = payload[0]
        neg: NegativeResponse | None = None
        for f in frames:
            d = f.data
            if not d:
                continue
            if d[0] == sid + 0x40:
                return d
            if d[0] == 0x7F and len(d) >= 3 and d[1] == sid:
                neg = NegativeResponse(sid, d[2])
        if neg is not None:
            raise neg
        raise NoResponse("Няма отговор от модула" + (f" ({', '.join(dict.fromkeys(msgs))})" if msgs else ""))

    def _honda_did_raw(self, addr: int, did: int, mode: str, timeout_s: float = 0.22) -> tuple[bytes | None, bool]:
        """Връща (данни или None, имало ли е отговор)."""
        payload = bytes([0x22, (did >> 8) & 0xFF, did & 0xFF])
        try:
            d = self._honda_uds(addr, payload, timeout_s, mode)
        except NegativeResponse:
            return None, True
        except NoResponse:
            return None, False
        if d[0] == 0x62 and len(d) >= 3 and d[1] == payload[1] and d[2] == payload[2]:
            return d[3:], True
        return None, True

    def honda_scan(self, progress: Callable[[float, str], None] | None = None,
                   cancel: threading.Event | None = None, full_range: bool = False) -> list[ModuleInfo]:
        with self.lock:
            def report(frac: float, text: str) -> None:
                if progress is not None:
                    progress(max(0.0, min(1.0, frac)), text)
                if cancel is not None and cancel.is_set():
                    raise Cancelled()

            self._ensure_honda()
            known = honda_can.known_addresses()
            candidates = list(known)
            if full_range:
                candidates += [a for a in range(0x00, 0x100) if a not in known]

            report(0.02, "Събуждане на модулите (3E 00 към 0x18DBEFF1)…")
            frames, _msgs = self._honda_exchange(honda_can.FUNCTIONAL_ID, None, b"\x3e\x00", 0.45, broadcast=True)
            woke: set[int] = set()
            for f in frames:
                if (f.header is not None and (f.header & 0xFFFFFF00) == 0x18DAF100
                        and len(f.data) >= 2 and f.data[0] == 0x7E):
                    woke.add(f.header & 0xFF)
            confirmed: dict[int, str] = {a: "functional" for a in woke}
            if cancel is not None and cancel.is_set():
                raise Cancelled()

            rest = [a for a in candidates if a not in confirmed]
            for i, a in enumerate(rest):
                report(0.06 + 0.34 * i / max(1, len(rest)), f"Проверка на адрес 0x{a:02X}…")
                try:
                    fr, _ = self._honda_exchange(honda_can.tx_id(a), honda_can.rx_id(a), b"\x3e\x00", 0.15)
                except DiagError:
                    fr = []
                if any(len(f.data) >= 2 and f.data[0] == 0x7E for f in fr):
                    confirmed[a] = "physical"

            # ABS (0x28) и EPS (0x30) често не отговарят на TesterPresent, а на четене на DID
            for a, did in ((0x28, 0x4000), (0x30, 0x4800)):
                if a in candidates and a not in confirmed:
                    data, _replied = self._honda_did_raw(a, did, "physical", 0.25)
                    if data is not None:
                        confirmed[a] = "chassis"

            modes: dict[int, str] = {}
            addrs = sorted(confirmed)
            modules: list[ModuleInfo] = []
            pgfi_addr: int | None = None
            for idx, a in enumerate(addrs):
                report(0.42 + 0.48 * idx / max(1, len(addrs)), f"Идентификация на модул 0x{a:02X}…")
                cache: dict[int, bytes | None] = {}
                state = {"mode": "physical"}

                def probe(did: int, _a: int = a, _cache: dict = cache, _state: dict = state):
                    if did in _cache:
                        return _cache[did]
                    data, replied = self._honda_did_raw(_a, did, _state["mode"], 0.22)
                    if not replied and _state["mode"] == "physical":
                        # физическата адресация не работи при този адаптер/кола - пробваме функционално
                        data, replied = self._honda_did_raw(_a, did, "functional", 0.3)
                        if replied:
                            _state["mode"] = "functional"
                    _cache[did] = data
                    return data

                hits = honda_can.identify(a, probe) if a in honda_can.CAN_RULES else []
                types: list[str] = []
                hints: list[str] = []
                for stype, hint in hits:
                    if stype not in types:
                        types.append(stype)
                        if hint:
                            hints.append(hint)
                names: list[str] = []
                for t in types:
                    nm = system_bg(t, hints[hints.index(t)] if t in hints else "")
                    if nm not in names:
                        names.append(nm)
                if not hits:
                    names = ["Непознат модул"] if a in honda_can.CAN_RULES else ["Непознат модул (няма HDS правило)"]
                mod = ModuleInfo(address=a, types=types, hints=hints, names=names,
                                 db_systems=db_systems_for_types(types),
                                 mode=state["mode"] if state["mode"] == "functional" else "physical")
                if "PGM-FI" in types and cache.get(0x2600) is not None and pgfi_addr is None:
                    pgfi_addr = a
                modes[a] = mod.mode
                modules.append(mod)

            self._modes = modes
            self._pgfi_addr = pgfi_addr
            self.modules = modules
            # кодове за неизправности за всеки намерен модул
            for idx, mod in enumerate(modules):
                report(0.90 + 0.09 * idx / max(1, len(modules)), f"Четене на кодове: 0x{mod.address:02X} — {mod.title}…")
                try:
                    mod.dtcs = self.honda_read_dtcs(mod)
                except DiagError as exc:
                    mod.dtcs = None
                    mod.dtcs_error = str(exc)
            report(1.0, f"Готово: открити {len(modules)} модула.")
            self._log("Honda сканиране: " + (", ".join(f"0x{m.address:02X} {m.title}" for m in modules) or "няма открити модули"))
            return modules

    def honda_read_dtcs(self, mod: ModuleInfo) -> list[UdsDtc]:
        with self.lock:
            payload = b"\x19\x02\xff"
            try:
                d = self._honda_uds(mod.address, payload, 0.3, mod.mode)
            except NoResponse:
                if mod.mode == "physical":
                    mod.mode = "functional"
                    self._modes[mod.address] = "functional"
                    d = self._honda_uds(mod.address, payload, 0.35, "functional")
                else:
                    raise
            if len(d) < 3 or d[0] != 0x59 or d[1] != 0x02:
                raise DiagError("Неочакван отговор при четене на кодовете (липсва 59 02).")
            return parse_uds_dtc_records(d[3:])

    def honda_clear_dtcs(self, mod: ModuleInfo) -> list[UdsDtc]:
        with self.lock:
            d = self._honda_uds(mod.address, b"\x14\xff\xff\xff", 0.5, mod.mode)
            if not d or d[0] != 0x54:
                raise DiagError("Модулът не потвърди изчистването на кодовете.")
            self._log(f"Изчистени кодове: 0x{mod.address:02X} {mod.title}")
            if any(t in mod.types for t in ("PGM-FI", "DIESEL", "CVT", "EAT", "i-SHIFT", "DCT")):
                self.obd_dtcs["stored"] = []
                self.obd_dtcs["pending"] = []
                self.freeze = None
            time.sleep(0.15)
            try:
                mod.dtcs = self.honda_read_dtcs(mod)
            except DiagError:
                mod.dtcs = []
            return mod.dtcs

    def _format_ident(self, did: int, data: bytes) -> str | None:
        if not data:
            return None
        if did == 0xF190:
            vin = extract_vin(b"\x49\x02\x01" + data)
            return vin
        text = "".join(chr(b) for b in data if 0x20 <= b <= 0x7E).strip()
        if text and len(text) >= max(2, int(len(data) * 0.7)):
            return text
        return "0x" + data.hex().upper()

    def honda_identify(self, mod: ModuleInfo) -> dict[str, str]:
        with self.lock:
            out: dict[str, str] = {}
            for did, label in honda_can.IDENT_DIDS:
                data, _replied = self._honda_did_raw(mod.address, did, mod.mode, 0.25)
                if not data:
                    continue
                text = self._format_ident(did, data)
                if text:
                    out[label] = text
            mod.ident = out
            self._log(f"Идентификация 0x{mod.address:02X}: {out.get('Номер на част (part number)', '—')}")
            return out

    def honda_read_pgfi(self) -> dict[str, float | None]:
        with self.lock:
            self._ensure_honda()
            addr = self._pgfi_addr if self._pgfi_addr is not None else 0x0E
            mode = self._modes.get(addr, "physical")
            req = bytes([0x22, (pgfi.PGMFI_DID >> 8) & 0xFF, pgfi.PGMFI_DID & 0xFF])
            try:
                d = self._honda_uds(addr, req, 0.4, mode)
            except NoResponse:
                if mode == "physical":
                    d = self._honda_uds(addr, req, 0.5, "functional")
                    self._modes[addr] = "functional"
                else:
                    raise
            if len(d) < 3 + 20:
                raise DiagError("Твърде кратък отговор за DID 0x2610.")
            live = pgfi.decode_pgfi(d[3:])
            self.honda_live = live
            return live

    @property
    def pgfi_address(self) -> int | None:
        """Адресът на PGM-FI модула, открит при последното сканиране (или None)."""
        return self._pgfi_addr

    # ------------------------------------------------------------- помощни
    def dtc_description(self, code: str, failure_type: int | None = None,
                        db_systems: list[str] | None = None) -> tuple[str | None, str | None]:
        try:
            return lookup_dtc(code, failure_type, db_systems)
        except Exception:  # noqa: BLE001
            return None, None

    def summary(self) -> dict:
        return {
            "vin": self.vin, "vin_info": self.vin_info, "adapter": getattr(self, "description", ""),
            "ident": self.ident, "protocol": self.protocol_text, "voltage": self.adapter_voltage,
            "modules": self.modules, "obd_dtcs": self.obd_dtcs, "monitor": self.monitor,
            "freeze": self.freeze, "calibration": self.calibration, "readiness": self.readiness,
        }
