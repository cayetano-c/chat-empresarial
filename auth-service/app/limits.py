"""Límite de peticiones por minuto (RF-SEC-06, CTRL-03)."""
import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    """Ventana deslizante: permite como máximo `limit` peticiones por `window` segundos
    para cada clave (aquí, la dirección IP)."""

    def __init__(self, limit: int, window_seconds: float = 60.0):
        self.limit = limit
        self.window = window_seconds
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, now: float = None) -> bool:
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True
