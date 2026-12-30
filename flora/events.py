"""Barramento de eventos: tudo que acontece (mensagem, emoção, pensamento...) passa por aqui."""
from __future__ import annotations

import threading
import time
from collections import deque
from typing import Callable


class EventBus:
    def __init__(self) -> None:
        self._subs: list[Callable[[dict], None]] = []
        self._lock = threading.Lock()
        self.history: deque = deque(maxlen=300)

    def subscribe(self, fn: Callable[[dict], None]) -> Callable[[], None]:
        with self._lock:
            self._subs.append(fn)

        def unsubscribe() -> None:
            with self._lock:
                if fn in self._subs:
                    self._subs.remove(fn)
        return unsubscribe

    def emit(self, type_: str, **data) -> dict:
        ev = {"type": type_, "ts": time.time(), **data}
        self.history.append(ev)
        with self._lock:
            subs = list(self._subs)
        for fn in subs:
            try:
                fn(ev)
            except Exception:
                pass
        return ev
