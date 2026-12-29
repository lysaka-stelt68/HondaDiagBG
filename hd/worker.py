"""Фонов опитващ цикъл за живи данни."""
from __future__ import annotations

import threading
import time
from typing import Callable

from .service import Cancelled


class PollWorker(threading.Thread):
    """Периодично изпълнява списък задачи (key, callable) и подава резултатите към on_sample.

    Спира се чрез stop_event; при грешка във време от цикъла вика on_error(key, exc) и
    продължава със следващия цикъл (страницата решава дали да спре).
    """

    def __init__(self, tasks: list[tuple[str, Callable]], on_sample: Callable[[float, str, object], None],
                 on_error: Callable[[str, Exception], None] | None = None, gap: float = 0.05,
                 period: float = 0.25, name: str = "poll") -> None:
        super().__init__(name=name, daemon=True)
        self.tasks = list(tasks)
        self.on_sample = on_sample
        self.on_error = on_error
        self.gap = gap
        self.period = period
        self.stop_event = threading.Event()

    def stop(self) -> None:
        self.stop_event.set()

    def run(self) -> None:  # noqa: D401
        while not self.stop_event.is_set():
            started = time.monotonic()
            for key, fn in self.tasks:
                if self.stop_event.is_set():
                    return
                try:
                    value = fn()
                except Cancelled:
                    return
                except Exception as exc:  # noqa: BLE001
                    if self.stop_event.is_set():
                        return
                    if self.on_error is not None:
                        try:
                            self.on_error(key, exc)
                        except Exception:  # noqa: BLE001
                            pass
                    break
                try:
                    self.on_sample(time.time(), key, value)
                except Exception:  # noqa: BLE001
                    pass
            elapsed = time.monotonic() - started
            wait = max(self.gap, self.period - elapsed)
            self.stop_event.wait(wait)
