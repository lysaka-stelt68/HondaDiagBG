"""Симулиран ELM327 + Honda (демо режим без автомобил).

SimElm има същия интерфейс като hd.elm327 транспортите (cmd/close/description) и емулира:
  * AT командите, които програмата използва (ATZ, ATE0, ATSP0/7, ATSH, ATCRA, ATCF/ATCM, ...);
  * OBD-II режими 01, 02, 03, 04, 07, 09, 0A през 11-битов CAN (7E8 отговори);
  * Honda 29-битов UDS: TesterPresent, DID четене (22), DTC (19 02), изчистване (14 FF FF FF),
    функционално събуждане на 0x18DBEFF1 и функционален OBD на 0x18DB33F1.

Демо автомобил: Honda Accord 2003, 2.4 (K24A4), VIN 1HGCM82633A004352.
"""
from __future__ import annotations

import math
import threading
import time

from . import pgfi
from .honda_can import OBD_FUNCTIONAL_ID, FUNCTIONAL_ID, reply_to, rx_id, tx_id
from .protocols import decode_monitor_status, dtc_bytes

VIN = "1HGCM82633A004352"
CAL_ID = b"HONDA-K24A4-CAL1"  # 16 байта
CVN = bytes([0x12, 0x34, 0x56, 0x78])


def _clamp(v: float, lo: int = 0, hi: int = 255) -> int:
    return max(lo, min(hi, int(round(v))))


def _bcd_trims(x: float) -> int:
    return _clamp(x * 128 / 100 + 128)


class _Module:
    def __init__(self, addr: int, ping: bool, dids: dict, dtcs: list[tuple[str, int, int, bool]],
                 f187: bytes = b"", f188: bytes = b"", f18a: bytes = b"", permanent: bool = False):
        self.addr = addr
        self.ping = ping
        self.dids = dids            # DID -> bytes | callable() -> bytes
        self.dtcs = dtcs            # (code, failure_type, status, permanent)
        self.f187 = f187
        self.f188 = f188
        self.f18a = f18a
        self.permanent = permanent

    def did(self, did: int):
        if did == 0xF190:
            return VIN.encode("ascii")
        if did == 0xF187 and self.f187:
            return self.f187
        if did == 0xF188 and self.f188:
            return self.f188
        if did == 0xF18A and self.f18a:
            return self.f18a
        if did == 0xF191 and self.f187:
            return b"HW-001"
        if did == 0xF193 and self.f187:
            return b"SN-00012345"
        if did in self.dids:
            val = self.dids[did]
            return val() if callable(val) else val
        return None


# PIDs, които демо ECU-то поддържа (Mode 01)
_SUPPORTED_PIDS = {
    0x01, 0x03, 0x04, 0x05, 0x06, 0x07, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x10, 0x11,
    0x13, 0x14, 0x15, 0x1C, 0x1F, 0x21, 0x23, 0x2F, 0x30, 0x31, 0x33, 0x3C, 0x41, 0x42, 0x43,
    0x44, 0x45, 0x46, 0x4F, 0x50, 0x51, 0x5C, 0x5E, 0xA6,
}
_MASK_PIDS = {0x00, 0x20, 0x40, 0x60, 0x80, 0xA0, 0xC0}


class SimElm:
    kind = "sim"
    description = "Демо симулатор (Honda Accord 2003, без кола)"

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._closed = False
        self._t0 = time.monotonic()
        self._reset_at_state()
        self.clear_time: float | None = None
        self._init_dtc()

    # ------------------------------------------------------------------ state
    def _reset_at_state(self) -> None:
        self.echo = True
        self.headers = False
        self.spaces = True
        self.lf = False
        self.protocol: int | None = None
        self.detected: int | None = None
        self.custom_header: int | None = None
        self.priority = 0x18
        self.filter: int | None = None
        self.filter_mask: int | None = None
        self.caf = True
        self.timeout_ms = 200
        self.fcsm = 0

    def _init_dtc(self) -> None:
        self.obd_stored = ["P0171", "P0301", "P0420"]
        self.obd_pending = ["P0300"]
        self.obd_permanent = ["P0420"]
        self.freeze: dict[int, int] | None = {0x02: 0, 0x03: 0x02, 0x04: 107, 0x05: 122, 0x06: 151, 0x07: 138,
                                              0x0B: 45, 0x0C: 5920, 0x0D: 54, 0x0E: 80, 0x0F: 66, 0x10: 1024,
                                              0x11: 56, 0x23: 360}
        self._modules: dict[int, _Module] = {
            0x0E: _Module(
                0x0E, True,
                {
                    0x2600: b"K24A4-ECM1",
                    0x2610: lambda: self._pgfi_bytes(),
                    0x2300: bytes(range(20, 44)),
                },
                [("P0171", 0x00, 0x2F, False), ("P0301", 0x00, 0x2F, False),
                 ("P0300", 0x00, 0x06, False), ("P0420", 0x00, 0x29, True)],
                f187=b"37820-5AA-A01", f188=b"5AA-A01", f18a=b"HONDA MOTOR CO.", permanent=True,
            ),
            0x28: _Module(
                0x28, False,
                {0x4000: bytes([0x41, 0x42, 0x53, 0x31, 0x00, 0x01, 0x02, 0x03] + list(range(30, 52)))},
                [("C0031", 0x14, 0x2F, False), ("C0020", 0x12, 0x29, False)],
                f187=b"57110-T2A-A01", f188=b"ABS-SW-02", f18a=b"BOSCH",
            ),
            0x30: _Module(
                0x30, False,
                {0x4800: bytes(list(range(60, 84)))},
                [("C1400", 0x11, 0x2F, False)],
                f187=b"53660-T2A-A01", f188=b"EPS-SW-01", f18a=b"JTEKT",
            ),
            0x53: _Module(
                0x53, True,
                {0x8000: bytes(list(range(10, 34)))},
                [("B0001", 0x13, 0x2F, False)],
                f187=b"77960-T2A-A01", f188=b"SRS-SW-01", f18a=b"AUTOLIV",
            ),
            0x60: _Module(
                0x60, True,
                {0x7000: bytes(list(range(40, 62)))},
                [("B1175", 0x00, 0x29, False)],
                f187=b"78100-T2A-A01", f188=b"MTR-SW-01", f18a=b"YAZAKI",
            ),
        }

    def _t(self) -> float:
        return time.monotonic() - self._t0

    def _monitors_complete(self) -> bool:
        return self.clear_time is None or (self._t() - self.clear_time) > 15.0

    def _live(self, t: float) -> dict:
        phase = t % 60.0
        rev = max(0.0, math.sin(math.pi * (phase - 25.0) / 10.0)) if 25.0 <= phase <= 35.0 else 0.0
        rpm = 760.0 + 22.0 * math.sin(0.7 * t) + 10.0 * math.sin(2.3 * t) + rev * 1900.0
        tps = 13.2 + rev * 22.0 + 0.5 * math.sin(0.9 * t)
        map_ = 32.0 + rev * 55.0 + 1.5 * math.sin(0.5 * t)
        maf = 2.6 + rev * 28.0 + 0.15 * math.sin(t)
        spark = 8.0 + rev * 18.0 + 1.2 * math.sin(1.3 * t)
        load = 18.0 + rev * 45.0 + 1.5 * math.sin(0.6 * t)
        ect = min(92.0, 62.0 + 0.22 * t)
        iat = 25.0 + 0.2 * math.sin(0.1 * t)
        volt = 13.8 + 0.15 * math.sin(0.3 * t) + rev * 0.5
        stft = 2.3 + 1.8 * math.sin(0.8 * t) + rev * 6.0
        ltft = 5.5
        o2a = 0.45 + 0.37 * math.sin(2.7 * t)
        o2b = 0.62 + 0.05 * math.sin(0.4 * t)
        rail = 3500.0 + 900.0 * rev + 40.0 * math.sin(0.7 * t)
        cat = min(780.0, 380.0 + t * 0.8 + rev * 350.0)
        return {"rpm": rpm, "tps": tps, "map": map_, "maf": maf, "spark": spark, "load": load,
                "ect": ect, "iat": iat, "volt": volt, "stft": stft, "ltft": ltft, "o2a": o2a,
                "o2b": o2b, "rail": rail, "cat": cat, "rev": rev, "t": t}

    def _pgfi_bytes(self) -> bytes:
        lv = self._live(self._t())
        b = bytearray(pgfi.PGMFI_DID_LEN)
        raw = int(lv["rpm"] * 4)
        b[6], b[7] = (raw >> 8) & 0xFF, raw & 0xFF
        b[8] = _clamp(lv["tps"] * 255 / 100)
        b[11] = _clamp(lv["ect"] + 40)
        b[13] = _clamp(lv["iat"] + 40)
        b[15] = _clamp(lv["map"])
        b[17] = 101
        b[18] = 0
        b[19] = _clamp(lv["load"] * 255 / 100)
        b[21] = _clamp((lv["spark"] + 64) * 2)
        b[22] = _clamp(lv["volt"] * 10)
        inj = int((2.0 + lv["rev"] * 10.0) / 0.004)
        b[24], b[25] = (inj >> 8) & 0xFF, inj & 0xFF
        b[30] = _clamp(35 * 255 / 100)
        gair = int(lv["maf"] * 100)
        b[34], b[35] = (gair >> 8) & 0xFF, gair & 0xFF
        b[36] = _clamp((lv["spark"] - 4 + 64) * 2)
        b[38] = _clamp(lv["ect"] - 3 + 40)
        b[42] = _clamp(lv["iat"] - 2 + 40)
        b[44] = _clamp(180 + lv["rev"] * 220)
        vb = int(lv["volt"] * 400)
        b[46], b[47] = (vb >> 8) & 0xFF, vb & 0xFF
        return bytes(b)

    # --------------------------------------------------------------- public API
    def close(self) -> None:
        self._closed = True

    def cmd(self, text: str, timeout: float = 2.0) -> str:
        with self._lock:
            up = text.strip().upper()
            if up.startswith("AT"):
                return self._at(up)
            return self._request(up)

    def inject_dtc(self, system: str, code: str) -> None:  # pragma: no cover - помощ за ръчни тестове
        raise NotImplementedError

    # ------------------------------------------------------------- AT команди
    def _at(self, up: str) -> str:
        if up == "ATZ":
            self._reset_at_state()
            return "ELM327 v1.5 (sim)"
        if up == "ATI":
            return "ELM327 v1.5 (sim)"
        if up == "ATRV":
            return f"{self._live(self._t())['volt']:.1f}V"
        if up in ("ATDP",):
            if self.protocol is None and self.detected is None:
                return "AUTO, ISO 15765-4 (CAN 11/500)"
            if self.protocol == 7 or (self.protocol is None and self.detected == 7):
                return "ISO 15765-4 (CAN 29/500)"
            return "ISO 15765-4 (CAN 11/500)"
        if up in ("ATDPN",):
            if self.protocol is None and self.detected is None:
                return "A0"
            if self.protocol is None:
                return f"A{self.detected:X}"
            return f"{self.protocol:X}"
        if up.startswith("ATSP"):
            arg = up[4:]
            if arg in ("0", "A"):
                self.protocol = None
                self.detected = None
                return "OK"
            try:
                self.protocol = int(arg, 16)
            except ValueError:
                return "?"
            self.custom_header = None
            return "OK"
        if up.startswith("ATE"):
            self.echo = up.endswith("1")
            return "OK"
        if up.startswith("ATL"):
            self.lf = up.endswith("1")
            return "OK"
        if up.startswith("ATS"):
            self.spaces = up.endswith("1")
            return "OK"
        if up.startswith("ATH"):
            self.headers = up.endswith("1")
            return "OK"
        if up.startswith("ATCAF"):
            self.caf = up.endswith("1")
            return "OK"
        if up.startswith("ATST"):
            try:
                self.timeout_ms = int(up[4:], 16) * 4
            except ValueError:
                return "?"
            return "OK"
        if up.startswith("ATCP"):
            try:
                self.priority = int(up[4:], 16) & 0xFF
            except ValueError:
                return "?"
            return "OK"
        if up.startswith("ATSH"):
            arg = up[4:].replace(" ", "")
            try:
                self.custom_header = int(arg, 16)
            except ValueError:
                return "?"
            return "OK"
        if up.startswith("ATCRA"):
            arg = up[5:].replace(" ", "")
            if not arg:
                self.filter = None
                self.filter_mask = None
                return "OK"
            try:
                self.filter = int(arg, 16)
            except ValueError:
                return "?"
            self.filter_mask = None
            return "OK"
        if up.startswith("ATCF"):
            try:
                self.filter = int(up[4:], 16)
            except ValueError:
                return "?"
            return "OK"
        if up.startswith("ATCM"):
            arg = up[4:]
            try:
                self.filter_mask = int(arg, 16) if arg else None
            except ValueError:
                return "?"
            return "OK"
        if up.startswith("ATFCSH") or up.startswith("ATFCSD"):
            return "OK"
        if up.startswith("ATFCSM"):
            self.fcsm = int(up[6:] or "0")
            return "OK"
        if up.startswith("ATAT") and up[4:5] in ("0", "1", "2"):
            return "OK"
        if up in ("ATPC", "ATAR", "ATAL", "ATNL", "ATR0", "ATR1"):
            return "OK"
        return "?"

    # ---------------------------------------------------------------- заявки
    def _filter_ok(self, hdr: int) -> bool:
        if self.filter is None:
            return True
        if self.filter_mask is not None:
            return (hdr & self.filter_mask) == (self.filter & self.filter_mask)
        return hdr == self.filter

    def _render(self, frames: list[tuple[int, bytes]]) -> str:
        lines: list[str] = []
        for hdr, payload in frames:
            if not self._filter_ok(hdr):
                continue
            for raw in self._isotp(payload):
                if not self.headers:
                    continue
                hstr = f"{hdr:08X}" if hdr > 0x7FF else f"{hdr:03X}"
                if self.spaces:
                    lines.append(hstr + " " + " ".join(f"{b:02X}" for b in raw))
                else:
                    lines.append(hstr + "".join(f"{b:02X}" for b in raw))
        return "\n".join(lines) if lines else "NO DATA"

    def _isotp(self, payload: bytes) -> list[bytes]:
        n = len(payload)
        if n <= 7:
            body = payload + bytes(7 - n)
            return [bytes([n]) + body]
        out = [bytes([0x10 | (n >> 8), n & 0xFF]) + payload[:6]]
        rest = payload[6:]
        seq = 1
        while rest:
            chunk = rest[:7]
            rest = rest[7:]
            out.append(bytes([0x20 | (seq & 0x0F)]) + chunk + bytes(7 - len(chunk)))
            seq += 1
        return out

    def _request(self, up: str) -> str:
        s = up.replace(" ", "")
        if not s or len(s) % 2:
            return "?"
        try:
            payload = bytes.fromhex(s)
        except ValueError:
            return "?"
        if not payload:
            return "?"
        if self.custom_header is None:
            if self.protocol in (None, 6):
                if self.protocol is None:
                    self.detected = 6
                resp = self._obd_payload(payload)
                if resp is None:
                    return "NO DATA"
                frames = [(0x7E8, resp)]
            elif self.protocol == 7:
                return self._functional_29(OBD_FUNCTIONAL_ID, payload)
            else:
                return "NO DATA"
            return self._render(frames)
        # 29-битов режим с ATSH
        if self.protocol not in (7, None):
            return "NO DATA"
        tx = (self.priority << 24) | (self.custom_header & 0xFFFFFF)
        if tx == FUNCTIONAL_ID or tx == OBD_FUNCTIONAL_ID:
            return self._functional_29(tx, payload)
        if (tx & 0xFFFF00FF) == 0x18DA00F1:
            target = (tx >> 8) & 0xFF
            mod = self._modules.get(target)
            if mod is None:
                return "NO DATA"
            reply = self._uds_reply(mod, payload)
            if reply is None:
                return "NO DATA"
            return self._render([(rx_id(target), reply)])
        return "NO DATA"

    def _functional_29(self, tx: int, payload: bytes) -> str:
        sid = payload[0]
        frames: list[tuple[int, bytes]] = []
        if tx == OBD_FUNCTIONAL_ID and sid in (0x01, 0x02, 0x03, 0x04, 0x07, 0x09, 0x0A):
            resp = self._obd_payload(payload)
            if resp is not None:
                frames.append((rx_id(0x0E), resp))
        else:
            for addr, mod in self._modules.items():
                reply = self._uds_reply(mod, payload)
                if reply is not None:
                    frames.append((rx_id(addr), reply))
        if not frames:
            return "NO DATA"
        return self._render(frames)

    # ------------------------------------------------------------------ UDS
    def _uds_reply(self, mod: _Module, payload: bytes) -> bytes | None:
        sid = payload[0]
        if sid == 0x3E:
            if len(payload) < 2:
                return bytes([0x7F, 0x3E, 0x13])
            if not mod.ping:
                return None
            if payload[1] & 0x80:
                return None
            return bytes([0x7E, payload[1] & 0x7F])
        if sid == 0x10:
            if len(payload) < 2:
                return bytes([0x7F, 0x10, 0x13])
            sub = payload[1] & 0x7F
            if sub in (0x01, 0x02, 0x03):
                return bytes([0x50, sub, 0x00, 0x32, 0x01, 0xF4])
            return bytes([0x7F, 0x10, 0x12])
        if sid == 0x11:
            return bytes([0x51, payload[1] if len(payload) > 1 else 0x01])
        if sid == 0x22:
            if len(payload) != 3:
                return bytes([0x7F, 0x22, 0x13])
            did = (payload[1] << 8) | payload[2]
            data = mod.did(did)
            if data is None:
                return bytes([0x7F, 0x22, 0x31])
            return bytes([0x62, payload[1], payload[2]]) + data
        if sid == 0x19:
            if len(payload) >= 2 and payload[1] == 0x02 and len(payload) == 3:
                mask = payload[2]
                recs = b"".join(dtc_bytes(c) + bytes([ft, st]) for c, ft, st, _perm in mod.dtcs if st & mask)
                return bytes([0x59, 0x02, 0xFF]) + recs
            return bytes([0x7F, 0x19, 0x12])
        if sid == 0x14:
            if payload == bytes([0x14, 0xFF, 0xFF, 0xFF]):
                if mod.permanent:
                    mod.dtcs = [d for d in mod.dtcs if d[3]]
                    self.obd_stored = []
                    self.obd_pending = []
                    self.freeze = None
                else:
                    mod.dtcs = []
                self.clear_time = self._t()
                return bytes([0x54])
            return bytes([0x7F, 0x14, 0x31])
        return bytes([0x7F, sid, 0x11])

    # ------------------------------------------------------------------ OBD
    def _status_bytes(self) -> bytes:
        """A, B, C, D за PID 01."""
        mil = bool(self.obd_stored)
        a = (0x80 if mil else 0) | (min(len(self.obd_stored), 0x7F) if mil else 0)
        complete = self._monitors_complete()
        b = 0xE5  # catalyst, EVAP, O2 sensor, O2 heater, EGR/VVT
        c = 0x07  # компоненти, горивна система, misfire; бензин
        e = 0x00 if complete else (0xE5)
        c |= 0x00 if complete else 0x70
        return bytes([a, b, c, e])

    def _encode_pid(self, pid: int, lv: dict) -> bytes | None:
        t = lv["t"]
        if pid in (0x01, 0x41):
            return self._status_bytes()
        if pid == 0x03:
            return bytes([0x02, 0x00])
        if pid == 0x04:
            return bytes([_clamp(lv["load"] * 255 / 100)])
        if pid == 0x05:
            return bytes([_clamp(lv["ect"] + 40)])
        if pid == 0x06:
            return bytes([_bcd_trims(lv["stft"])])
        if pid == 0x07:
            return bytes([_bcd_trims(lv["ltft"])])
        if pid == 0x0A:
            return bytes([83])
        if pid == 0x0B:
            return bytes([_clamp(lv["map"])])
        if pid == 0x0C:
            raw = int(lv["rpm"] * 4)
            return bytes([(raw >> 8) & 0xFF, raw & 0xFF])
        if pid == 0x0D:
            return bytes([0])
        if pid == 0x0E:
            return bytes([_clamp((lv["spark"] + 64) * 2)])
        if pid == 0x0F:
            return bytes([_clamp(lv["iat"] + 40)])
        if pid == 0x10:
            raw = int(lv["maf"] * 100)
            return bytes([(raw >> 8) & 0xFF, raw & 0xFF])
        if pid == 0x11:
            return bytes([_clamp(lv["tps"] * 255 / 100)])
        if pid == 0x13:
            return bytes([0x03])
        if pid == 0x14:
            return bytes([_clamp(lv["o2a"] * 200), 0xFF])
        if pid == 0x15:
            return bytes([_clamp(lv["o2b"] * 200), 0xFF])
        if pid == 0x1C:
            return bytes([0x01])
        if pid == 0x1F:
            return bytes([int(t / 256) & 0xFF, int(t) & 0xFF])
        if pid == 0x21:
            raw = 12 if self.obd_stored else 0
            return bytes([(raw >> 8) & 0xFF, raw & 0xFF])
        if pid == 0x23:
            raw = int(lv["rail"] / 10)
            return bytes([(raw >> 8) & 0xFF, raw & 0xFF])
        if pid == 0x2F:
            return bytes([_clamp(62 * 255 / 100)])
        if pid == 0x30:
            return bytes([5])
        if pid == 0x31:
            raw = 0 if self.clear_time and (t - self.clear_time) < 100000 else 40
            return bytes([(raw >> 8) & 0xFF, raw & 0xFF])
        if pid == 0x33:
            return bytes([101])
        if pid == 0x3C:
            raw = int((lv["cat"] + 40) * 10)
            return bytes([(raw >> 8) & 0xFF, raw & 0xFF])
        if pid == 0x42:
            raw = int(lv["volt"] * 1000)
            return bytes([(raw >> 8) & 0xFF, raw & 0xFF])
        if pid == 0x43:
            raw = _clamp((lv["load"] + 5) * 255 / 100 * 2)
            return bytes([(raw >> 8) & 0xFF, raw & 0xFF])
        if pid == 0x44:
            raw = int(lv["stft"] * 100)  # λ ~ 1.00 ± трим
            raw = max(0, min(131072, int((1.0 + lv["stft"] / 100.0) * 32768)))
            return bytes([(raw >> 8) & 0xFF, raw & 0xFF])
        if pid == 0x45:
            return bytes([_clamp(lv["tps"] * 255 / 100)])
        if pid == 0x46:
            return bytes([22 + 40])
        if pid == 0x4F:
            return bytes([0, int(t / 60) & 0xFF])
        if pid == 0x50:
            return bytes([0, int(t / 60) & 0xFF])
        if pid == 0x51:
            return bytes([0x01])
        if pid == 0x5C:
            return bytes([_clamp(lv["ect"] + 32)])
        if pid == 0x5E:
            raw = int((0.8 + lv["rev"] * 8.0) * 20)
            return bytes([(raw >> 8) & 0xFF, raw & 0xFF])
        if pid == 0xA6:
            raw = 2453000
            return bytes([(raw >> 24) & 0xFF, (raw >> 16) & 0xFF, (raw >> 8) & 0xFF, raw & 0xFF])
        return None

    def _support_mask(self, base: int) -> bytes:
        universe = _SUPPORTED_PIDS | {0x20, 0x40, 0x60}
        bits = 0
        for i in range(1, 33):
            if (base + i) in universe:
                bits |= 1 << (32 - i)
        return bits.to_bytes(4, "big")

    def _obd_payload(self, payload: bytes) -> bytes | None:
        mode = payload[0]
        lv = self._live(self._t())
        if mode == 0x01:
            if len(payload) < 2:
                return bytes([0x7F, 0x01, 0x13])
            pid = payload[1]
            if pid in _MASK_PIDS and pid <= 0x60:
                return bytes([0x41, pid]) + self._support_mask(pid)
            enc = self._encode_pid(pid, lv)
            if enc is None:
                return bytes([0x7F, 0x01, 0x12])
            return bytes([0x41, pid]) + enc
        if mode == 0x02:
            if len(payload) < 2:
                return bytes([0x7F, 0x02, 0x13])
            pid = payload[1]
            if self.freeze is None or pid not in self.freeze:
                return bytes([0x7F, 0x02, 0x12])
            if pid == 0x02:
                return bytes([0x42, 0x02, 0x00]) + dtc_bytes("P0171")
            val = self.freeze[pid]
            if pid in (0x0C, 0x23):
                return bytes([0x42, pid, 0x00, (val >> 8) & 0xFF, val & 0xFF])
            return bytes([0x42, pid, 0x00, val & 0xFF])
        if mode == 0x03:
            return bytes([0x43]) + b"".join(dtc_bytes(c) for c in self.obd_stored)
        if mode == 0x04:
            self.obd_stored = []
            self.obd_pending = []
            self.freeze = None
            self.clear_time = self._t()
            eng = self._modules.get(0x0E)
            if eng is not None:
                eng.dtcs = [d for d in eng.dtcs if d[3]]
            return bytes([0x44])
        if mode == 0x07:
            return bytes([0x47]) + b"".join(dtc_bytes(c) for c in self.obd_pending)
        if mode == 0x0A:
            return bytes([0x4A]) + b"".join(dtc_bytes(c) for c in self.obd_permanent)
        if mode == 0x09:
            if len(payload) < 2:
                return bytes([0x7F, 0x09, 0x13])
            pid = payload[1]
            if pid == 0x02:
                return bytes([0x49, 0x02, 0x01]) + VIN.encode("ascii")
            if pid == 0x04:
                return bytes([0x49, 0x04, 0x01]) + CAL_ID
            if pid == 0x06:
                return bytes([0x49, 0x06, 0x01]) + CVN
            if pid == 0x00:
                return bytes([0x49, 0x00, 0x55, 0x00, 0x00, 0x00])
            return bytes([0x7F, 0x09, 0x12])
        return bytes([0x7F, mode, 0x11])
