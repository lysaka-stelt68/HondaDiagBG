"""Връзка с ELM327: USB/Bluetooth сериен порт или Wi-Fi (TCP)."""
from __future__ import annotations

import socket
import threading
import time


class ElmError(Exception):
    """Грешка при комуникация с ELM327 адаптера."""


BAUD_RATES = (38400, 115200, 9600, 230400, 500000, 1000000)


class _BaseElm:
    """Обща логика за изпращане на AT/диагностични команди и четене до prompt '>'."""

    kind = "?"
    description = ""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._closed = True

    # -- за наследяване -------------------------------------------------------
    def _write(self, data: bytes) -> None:
        raise NotImplementedError

    def _read(self, timeout: float) -> bytes:
        raise NotImplementedError

    def _flush_input(self) -> None:
        raise NotImplementedError

    def close(self) -> None:
        self._closed = True

    # -- общ интерфейс --------------------------------------------------------
    def cmd(self, text: str, timeout: float = 2.0) -> str:
        """Изпраща команда и връща отговора без ехото и без '>'."""
        if self._closed:
            raise ElmError("Няма връзка с адаптера.")
        with self._lock:
            self._flush_input()
            try:
                self._write((text + "\r").encode("ascii", errors="ignore"))
            except Exception as exc:  # noqa: BLE001
                raise ElmError(f"Грешка при запис към адаптера: {exc}") from exc
            buf = bytearray()
            deadline = time.monotonic() + timeout
            while True:
                remain = deadline - time.monotonic()
                if remain <= 0:
                    break
                try:
                    chunk = self._read(min(remain, 0.25))
                except Exception as exc:  # noqa: BLE001
                    if buf:
                        break
                    raise ElmError(f"Грешка при четене от адаптера: {exc}") from exc
                if chunk:
                    buf.extend(chunk)
                    if b">" in chunk:
                        break
                elif b">" in buf:
                    break
            if b">" not in buf:
                partial = buf.decode("ascii", errors="replace")
                if partial.strip():
                    # частичен отговор - връщаме го, за да може викащият да прецени
                    return self._clean(partial, text)
                raise ElmError("Адаптерът не отговаря (изтече времето за изчакване).")
            return self._clean(buf.decode("ascii", errors="replace"), text)

    @staticmethod
    def _clean(raw: str, sent: str) -> str:
        out: list[str] = []
        sent_norm = sent.replace(" ", "").upper()
        for ln in raw.replace("\r", "\n").split("\n"):
            ln = ln.replace(">", "").strip()
            if not ln:
                continue
            if not out and ln.replace(" ", "").upper() == sent_norm:
                continue  # ехо на командата
            out.append(ln)
        return "\n".join(out)


class Elm327Serial(_BaseElm):
    kind = "serial"

    def __init__(self, port: str, baud: int | None = None, log=None) -> None:
        super().__init__()
        try:
            import serial  # pyserial
        except Exception as exc:  # noqa: BLE001
            raise ElmError("Липсва pyserial.") from exc
        self._serial_mod = serial
        self.port = port
        self.baud: int | None = None
        self._ser = None
        self._log = log
        rates = [baud] if baud else list(BAUD_RATES)
        errors: list[str] = []
        # ELM327 може да е на различен baud - пробваме докато не отговори с "ELM"/"OK"/">"
        for rate in rates:
            if rate is None:
                continue
            try:
                ser = serial.Serial(port, baudrate=rate, timeout=0.05, write_timeout=1.0,
                                    bytesize=8, parity="N", stopbits=1)
            except Exception as exc:  # noqa: BLE001
                msg = str(exc)
                if "PermissionError" in msg or "Access is denied" in msg or "busy" in msg.lower():
                    raise ElmError(f"Портът {port} се използва от друга програма.") from exc
                errors.append(f"{rate}: {exc}")
                continue
            self._ser = ser
            if self._probe(ser):
                self.baud = rate
                self._closed = False
                self.description = f"{port} @ {rate} baud"
                return
            try:
                ser.close()
            except Exception:  # noqa: BLE001
                pass
            self._ser = None
        detail = errors[-1] if errors else "няма отговор"
        raise ElmError(f"ELM327 не отговори на порт {port} ({detail}). Проверете кабела, захранването и дали адаптерът е включен в OBD-II буксата.")

    @staticmethod
    def _probe(ser) -> bool:
        try:
            ser.reset_input_buffer()
            ser.reset_output_buffer()
            ser.write(b"\r")
            time.sleep(0.05)
            ser.read(256)
            ser.write(b"ATI\r")
            deadline = time.monotonic() + 0.9
            buf = b""
            while time.monotonic() < deadline:
                chunk = ser.read(256)
                if chunk:
                    buf += chunk
                    if b">" in buf:
                        break
                    continue
                # при грешен baud няма отговор - изчакваме до края на срока
                if buf and b"\r" in buf and b">" in buf:
                    break
            up = buf.upper()
            # ELM327 / STN / OBDLink клонингите отговарят с ELM, STN, OBDLink или OK
            return b"ELM" in up or b"STN" in up or b"OBDLINK" in up or (b">" in buf and b"OK" in up)
        except Exception:  # noqa: BLE001
            return False

    def _write(self, data: bytes) -> None:
        self._ser.write(data)
        self._ser.flush()

    def _read(self, timeout: float) -> bytes:
        self._ser.timeout = max(0.01, min(timeout, 0.25))
        return self._ser.read(4096)

    def _flush_input(self) -> None:
        try:
            self._ser.reset_input_buffer()
        except Exception:  # noqa: BLE001
            pass

    def close(self) -> None:
        with self._lock:
            self._closed = True
            if self._ser is not None:
                try:
                    self._ser.close()
                except Exception:  # noqa: BLE001
                    pass
                self._ser = None


class Elm327Wifi(_BaseElm):
    kind = "wifi"

    def __init__(self, host: str, port: int = 35000) -> None:
        super().__init__()
        self.host = host
        self.port = port
        try:
            self._sock = socket.create_connection((host, port), timeout=5.0)
        except OSError as exc:
            raise ElmError(f"Не мога да се свържа с {host}:{port} ({exc}). Проверете Wi-Fi мрежата на адаптера (обикновено 192.168.0.10, порт 35000).") from exc
        self._sock.settimeout(0.1)
        self._closed = False
        self.description = f"Wi-Fi {host}:{port}"
        # кратка синхронизация
        try:
            self._sock.sendall(b"\r")
            time.sleep(0.1)
            self._sock.recv(1024)
        except OSError:
            pass

    def _write(self, data: bytes) -> None:
        self._sock.sendall(data)

    def _read(self, timeout: float) -> bytes:
        self._sock.settimeout(max(0.02, min(timeout, 0.25)))
        try:
            return self._sock.recv(4096)
        except socket.timeout:
            return b""

    def _flush_input(self) -> None:
        try:
            self._sock.setblocking(False)
            while True:
                data = self._sock.recv(4096)
                if not data:
                    break
        except OSError:
            pass
        finally:
            try:
                self._sock.setblocking(True)
            except OSError:
                pass

    def close(self) -> None:
        with self._lock:
            self._closed = True
            try:
                self._sock.close()
            except Exception:  # noqa: BLE001
                pass


def list_serial_ports() -> list[str]:
    """Списък с наличните COM портове."""
    try:
        from serial.tools import list_ports
    except Exception:  # noqa: BLE001
        return []
    ports = []
    for p in list_ports.comports():
        ports.append(p.device)
    return sorted(ports, key=lambda s: int("".join(ch for ch in s if ch.isdigit()) or 0))
