"""Тестове на ядрото (без GUI). Стартиране:  python -m unittest discover -s tests -v"""
from __future__ import annotations

import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hd import honda_can, obd_pids, pgfi  # noqa: E402
from hd.dtc_lookup import lookup_dtc  # noqa: E402
from hd.protocols import (decode_monitor_status, dtc_bytes, extract_vin, parse_frames, parse_obd_dtcs,  # noqa: E402
                          parse_uds_dtc_records, sae_code)
from hd.report import build_report, render_html, render_text  # noqa: E402
from hd.service import Backend, DiagError, NoResponse  # noqa: E402


class ProtocolTests(unittest.TestCase):
    def test_parse_11bit_single_frame(self):
        frames, msgs = parse_frames("7E8 06 41 00 BE 3F A8 13")
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].header, 0x7E8)
        self.assertEqual(frames[0].data, bytes.fromhex("4100BE3FA813"))
        self.assertEqual(msgs, [])

    def test_parse_without_spaces(self):
        frames, _ = parse_frames("7E8064100BE3FA813")
        self.assertEqual(frames[0].header, 0x7E8)
        self.assertEqual(frames[0].data, bytes.fromhex("4100BE3FA813"))

    def test_parse_11bit_multi_frame(self):
        text = "7E8 10 14 49 02 01 31 48 47\n7E8 21 43 4D 38 32 36 33 33\n7E8 22 41 30 30 34 33 35 32"
        frames, _ = parse_frames(text)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].data[0:3], b"\x49\x02\x01")
        self.assertEqual(extract_vin(frames[0].data), "1HGCM82633A004352")

    def test_parse_29bit_frames(self):
        text = "18DAF10E 05 62 26 00 4B 32\n18DAF10E 02 7E 00 00 00 00 00 00"
        frames, _ = parse_frames(text)
        self.assertEqual([f.header for f in frames], [0x18DAF10E, 0x18DAF10E])
        self.assertEqual(frames[0].data, bytes.fromhex("6226004B32"))
        self.assertEqual(frames[1].data, bytes.fromhex("7E00"))

    def test_parse_29bit_multi_frame(self):
        # 20 байта = FF (6) + CF (7) + CF (7)
        payload = bytes.fromhex("62F190") + b"1HGCM82633A004352"
        first = bytes([0x10, len(payload)]) + payload[:6]
        rest = payload[6:]
        lines = ["18DAF10E " + first.hex().upper()]
        seq = 1
        while rest:
            chunk, rest = rest[:7], rest[7:]
            lines.append("18DAF10E " + (bytes([0x20 | seq]) + chunk).hex().upper())
            seq += 1
        frames, _ = parse_frames("\n".join(lines))
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].data, payload)

    def test_error_lines(self):
        frames, msgs = parse_frames("SEARCHING...\nUNABLE TO CONNECT\n")
        self.assertEqual(frames, [])
        self.assertIn("SEARCHING", msgs)
        self.assertIn("UNABLE TO CONNECT", msgs)
        frames, msgs = parse_frames("NO DATA")
        self.assertEqual(frames, [])
        self.assertIn("NO DATA", msgs)

    def test_dtc_codec_roundtrip(self):
        for code in ("P0171", "P0301", "P0420", "C0031", "B0001", "U0100", "P2A00"):
            self.assertEqual(sae_code(*dtc_bytes(code)), code)

    def test_parse_obd_dtcs_ignores_padding(self):
        data = bytes.fromhex("0171 0301 0000")
        self.assertEqual(parse_obd_dtcs(data), ["P0171", "P0301"])

    def test_parse_uds_dtc_records(self):
        recs = parse_uds_dtc_records(dtc_bytes("C0031") + bytes([0x14, 0x2F]))
        self.assertEqual(len(recs), 1)
        r = recs[0]
        self.assertEqual(r.code, "C0031")
        self.assertEqual(r.failure_type, 0x14)
        self.assertEqual(r.status, 0x2F)
        self.assertEqual(r.display, "C0031-14")
        self.assertEqual(r.kind, "confirmed")
        self.assertIn("Провален тест", r.flags)

    def test_kind_mapping(self):
        self.assertEqual(parse_uds_dtc_records(dtc_bytes("P0300") + bytes([0, 0x06]))[0].kind, "pending")
        self.assertEqual(parse_uds_dtc_records(dtc_bytes("P0420") + bytes([0, 0x29]))[0].kind, "confirmed")
        self.assertEqual(parse_uds_dtc_records(dtc_bytes("P0420") + bytes([0, 0x20]))[0].kind, "stored")
        self.assertEqual(parse_uds_dtc_records(dtc_bytes("P0420") + bytes([0, 0x10]))[0].kind, "incomplete")

    def test_monitor_status(self):
        # MIL + 3 кода; C=0x07 (трите непрекъснати, бензин), D=0xE5, E=0x00 -> всичко завършено
        m = decode_monitor_status(bytes([0x83, 0xE5, 0x07, 0x00]))
        self.assertTrue(m["mil"])
        self.assertEqual(m["dtc_count"], 3)
        self.assertEqual(m["ignition"], "бензин")
        self.assertFalse(any(c["incomplete"] for c in m["continuous"] + m["noncontinuous"]))
        self.assertEqual(len(m["continuous"]), 3)
        m2 = decode_monitor_status(bytes([0x00, 0xE5, 0x07, 0xE5]))
        self.assertFalse(m2["mil"])
        self.assertTrue(all(c["incomplete"] for c in m2["noncontinuous"]))

    def test_supported_pid_mask(self):
        # 0xBE 0x3F 0xA8 0x13 -> PIDs 1,3,4,5,6,7,0x0B,0x0C,0x0D,0x0E,0x0F,0x10,0x11,0x13,0x15,0x1C,0x1F,0x20
        pids = obd_pids.mask_pids(bytes.fromhex("BE3FA813"), 0)
        for p in (0x01, 0x0C, 0x20, 0x1C):
            self.assertIn(p, pids)
        self.assertNotIn(0x02, pids)


class DtcLookupTests(unittest.TestCase):
    def test_sae(self):
        desc, src = lookup_dtc("P0171")
        self.assertEqual(src, "SAE")
        self.assertIn("Lean", desc)

    def test_honda_specific(self):
        desc, src = lookup_dtc("C0031", 0x14, ["CANABS"])
        self.assertEqual(src, "Honda")
        self.assertIn("Left Front Wheel Speed Sensor", desc)
        desc, src = lookup_dtc("B0001", 0x13, ["CANSRS"])
        self.assertEqual(src, "Honda")
        self.assertIn("airbag", desc.lower())

    def test_unknown(self):
        desc, src = lookup_dtc("P3999")
        self.assertIsNone(src)


class SimulatedBackendTests(unittest.TestCase):
    def setUp(self):
        self.b = Backend()
        self.b.log_cb = lambda _line: None
        self.b.connect("sim")

    def tearDown(self):
        self.b.disconnect(quiet=True)

    def test_connection_and_vin(self):
        self.assertEqual(self.b.vin, "1HGCM82633A004352")
        self.assertEqual(self.b.vin_info.get("make"), "Honda")
        self.assertEqual(self.b.vin_info.get("year"), "2003")
        self.assertEqual(self.b.protocol_num, 6)
        self.assertIsNotNone(self.b.adapter_voltage)
        self.assertIn(0x0C, self.b.supported_pids)
        self.assertIn(0x42, self.b.supported_pids)

    def test_pids(self):
        rpm = self.b.read_pid(0x0C)
        self.assertGreater(rpm, 500)
        self.assertEqual(self.b.read_pid(0x0D), 0)
        self.assertEqual(self.b.read_pid(0x05), 62)  # в началото
        self.assertAlmostEqual(self.b.read_pid(0x42), 13.8, delta=0.5)
        self.assertEqual(self.b.read_pid(0xA6), 245300)
        self.assertAlmostEqual(self.b.read_pid(0x23), 3500, delta=250)  # кПа
        self.assertIsInstance(self.b.read_pid(0x03), str)
        with self.assertRaises(DiagError):
            self.b.read_pid(0x02)  # неподдържан PID -> отрицателен отговор

    def test_status(self):
        m = self.b.read_status()
        self.assertTrue(m["mil"])
        self.assertEqual(m["dtc_count"], 3)
        self.assertEqual(len(m["continuous"]), 3)
        self.assertGreaterEqual(len(m["noncontinuous"]), 4)

    def test_obd_dtcs_and_freeze(self):
        dt = self.b.read_dtcs_obd()
        self.assertEqual(dt["stored"], ["P0171", "P0301", "P0420"])
        self.assertEqual(dt["pending"], ["P0300"])
        self.assertEqual(dt["permanent"], ["P0420"])
        ff = self.b.read_freeze_frame()
        self.assertEqual(ff["dtc"], "P0171")
        vals = {pid: v for pid, _n, v, _u in ff["values"]}
        self.assertEqual(vals[0x0C], 1480.0)
        self.assertEqual(vals[0x05], 82.0)

    def test_calibration(self):
        cal = self.b.read_calibration()
        self.assertEqual(cal["cvn"], ["12345678"])
        self.assertEqual(cal["cal_id"], ["HONDA-K24A4-CAL1"])

    def test_obd_clear(self):
        self.b.read_dtcs_obd()
        self.b.clear_dtcs_obd()
        self.assertEqual(self.b.obd_dtcs["stored"], [])
        self.assertEqual(self.b.obd_dtcs["permanent"], ["P0420"])
        dt = self.b.read_dtcs_obd()
        self.assertEqual(dt["stored"], [])
        self.assertEqual(dt["pending"], [])
        self.assertEqual(dt["permanent"], ["P0420"])
        self.assertFalse(self.b.monitor["mil"])
        self.assertIsNone(self.b.read_freeze_frame())
        self.assertTrue(any(c["incomplete"] for c in self.b.monitor["continuous"]))

    def test_honda_scan(self):
        progress = []
        mods = self.b.honda_scan(progress=lambda f, t: progress.append((f, t)))
        self.assertTrue(progress and abs(progress[-1][0] - 1.0) < 1e-9)
        by_addr = {m.address: m for m in mods}
        self.assertEqual(sorted(by_addr), [0x0E, 0x28, 0x30, 0x53, 0x60])
        self.assertIn("PGM-FI", by_addr[0x0E].types)
        self.assertIn("CVT", by_addr[0x0E].types)
        self.assertIn("HONDA ABS", by_addr[0x28].types)
        self.assertIn("EPS", by_addr[0x30].types)
        self.assertIn("SRS", by_addr[0x53].types)
        self.assertIn("METER", by_addr[0x60].types)
        self.assertEqual([d.display for d in by_addr[0x28].dtcs], ["C0031-14", "C0020-12"])
        self.assertEqual([d.display for d in by_addr[0x30].dtcs], ["C1400-11"])
        self.assertEqual([d.display for d in by_addr[0x53].dtcs], ["B0001-13"])
        self.assertEqual([d.display for d in by_addr[0x60].dtcs], ["B1175-00"])
        self.assertEqual(len(by_addr[0x0E].dtcs), 4)
        self.assertEqual(self.b._pgfi_addr, 0x0E)

    def test_honda_cancel(self):
        import threading
        ev = threading.Event()
        ev.set()
        from hd.service import Cancelled
        with self.assertRaises(Cancelled):
            self.b.honda_scan(cancel=ev)

    def test_module_identify(self):
        mods = self.b.honda_scan()
        m0 = mods[0]
        ident = self.b.honda_identify(m0)
        self.assertEqual(ident.get("VIN"), "1HGCM82633A004352")
        self.assertEqual(ident.get("Номер на част (part number)"), "37820-5AA-A01")
        self.assertEqual(ident.get("Доставчик / система"), "HONDA MOTOR CO.")

    def test_module_clear_and_reread(self):
        mods = self.b.honda_scan()
        eng = mods[0]
        left = self.b.honda_clear_dtcs(eng)
        self.assertEqual([d.display for d in left], ["P0420-00"])  # постоянното остава
        self.assertEqual(self.b.obd_dtcs["stored"], [])
        abs_mod = next(m for m in mods if m.address == 0x28)
        left_abs = self.b.honda_clear_dtcs(abs_mod)
        self.assertEqual(left_abs, [])
        # повторно четене на модула
        self.assertEqual(self.b.honda_read_dtcs(abs_mod), [])

    def test_pgfi_live(self):
        live = self.b.honda_read_pgfi()
        self.assertAlmostEqual(live["ECT"], 62.0, delta=3)
        self.assertGreater(live["NE"], 600)
        self.assertGreater(live["MAP"], 20)
        for sig in pgfi.SIGNALS:
            self.assertIn(sig.key, live)
        # след Honda режим OBD отново работи (превключване на протокола)
        self.assertGreater(self.b.read_pid(0x0C), 500)

    def test_uds_negative_unknown_did(self):
        mods = self.b.honda_scan()
        data, replied = self.b._honda_did_raw(0x28, 0x1234, "physical")
        self.assertTrue(replied)
        self.assertIsNone(data)

    def test_report(self):
        self.b.read_dtcs_obd()
        self.b.read_freeze_frame()
        self.b.read_readiness()
        self.b.honda_scan()
        self.b.honda_identify(self.b.modules[0])
        data = build_report(self.b)
        self.assertEqual(data["vin"], "1HGCM82633A004352")
        self.assertEqual(len(data["modules"]), 5)
        self.assertTrue(any(x["code"] == "P0171" for x in data["obd_dtcs"]))
        abs_mod = next(m for m in data["modules"] if m["address"] == "0x28")
        self.assertTrue(any(x["code"] == "C0031-14" and "Left Front" in x["desc"] for x in abs_mod["dtcs"]))
        html_out = render_html(data)
        self.assertIn("HondaDiag BG", html_out)
        self.assertIn("C0031-14", html_out)
        self.assertIn("1HGCM82633A004352", html_out)
        txt = render_text(data)
        self.assertIn("ДИАГНОСТИЧЕН ОТЧЕТ", txt)
        self.assertIn("0x28", txt)

    def test_require_generic_after_honda(self):
        self.b.honda_scan()
        # OBD четенето автоматично връща 11-битовия режим
        self.assertEqual(self.b.read_pid(0x05), 62)


class _SimTcpServer:
    """Малък TCP сървър, който говори като ELM327 (за тест на Wi-Fi транспорта)."""

    def __init__(self):
        import socket
        import threading
        from hd.simulator import SimElm

        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._socket.bind(("127.0.0.1", 0))
        self._socket.listen(1)
        self.port = self._socket.getsockname()[1]
        self._sim = SimElm()
        self._stop = False
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        try:
            conn, _ = self._socket.accept()
        except OSError:
            return
        with conn:
            buf = b""
            while not self._stop:
                try:
                    data = conn.recv(1024)
                except OSError:
                    break
                if not data:
                    break
                buf += data
                while b"\r" in buf:
                    cmd, buf = buf.split(b"\r", 1)
                    text = cmd.decode("ascii", "ignore").strip()
                    if not text:
                        continue
                    resp = self._sim.cmd(text)
                    out = (text + "\r") if self._sim.echo else ""
                    out += resp + "\r\r>"
                    conn.sendall(out.encode("ascii", "replace"))

    def close(self):
        self._stop = True
        try:
            self._socket.close()
        except OSError:
            pass


class WifiTransportTests(unittest.TestCase):
    """Проверява реалния мрежов транспорт (Elm327Wifi + _BaseElm.cmd) срещу симулатора по TCP."""

    def test_full_flow_over_tcp(self):
        server = _SimTcpServer()
        b = Backend()
        b.log_cb = lambda _line: None
        try:
            b.connect("wifi", host="127.0.0.1", tcp_port=server.port)
            self.assertEqual(b.vin, "1HGCM82633A004352")
            self.assertGreater(b.read_pid(0x0C), 500)
            dt = b.read_dtcs_obd()
            self.assertIn("P0171", dt["stored"])
            mods = b.honda_scan()
            self.assertEqual(len(mods), 5)
            self.assertIn("HONDA ABS", next(m for m in mods if m.address == 0x28).types)
            live = b.honda_read_pgfi()
            self.assertGreater(live["NE"], 600)
            self.assertGreater(b.read_pid(0x05), 40)
            b.disconnect()
            self.assertFalse(b.connected)
        finally:
            server.close()


class RuleTests(unittest.TestCase):
    def test_match_rule(self):
        calls = []

        def probe(did):
            calls.append(did)
            return {0x2600: b"\x01\x02", 0x2200: None}.get(did)

        self.assertTrue(honda_can.match_rule("comms_ok & did:2600=ok", True, probe))
        self.assertTrue(honda_can.match_rule("comms_ok & did:2200=noreply & did:2600=ok", True, probe))
        self.assertFalse(honda_can.match_rule("comms_ok & did:2600=noreply", True, probe))
        self.assertFalse(honda_can.match_rule("comms_ok & did:2600=ok", False, probe))

    def test_l8_rule(self):
        self.assertTrue(honda_can.match_rule("comms_ok & did:A800=ok & l_8 > 31", True, lambda d: bytes([40])))
        self.assertFalse(honda_can.match_rule("comms_ok & did:A800=ok & l_8 > 31", True, lambda d: bytes([31])))
        self.assertTrue(honda_can.match_rule("comms_ok & did:A800=ok & l_8 <= 31", True, lambda d: bytes([31])))

    def test_addresses_helpers(self):
        self.assertEqual(honda_can.tx_id(0x0E), 0x18DA0EF1)
        self.assertEqual(honda_can.rx_id(0x0E), 0x18DAF10E)
        self.assertEqual(honda_can.reply_to(0x18DAF10E), 0x18DA0EF1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
