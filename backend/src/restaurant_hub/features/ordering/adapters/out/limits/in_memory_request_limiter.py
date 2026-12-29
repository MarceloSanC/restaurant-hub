"""Adapter de saída: o `RequestLimiter` na memória do processo (ADR 11.4.0001 §6).

Serve enquanto a API roda num processo só: com dois, cada um conta o seu e o limite dobra. Reiniciar
zera a contagem, que é de um minuto.
"""

import math
import threading
import time
from collections import Counter
from collections.abc import Callable
from typing import Final

WINDOW_SECONDS: Final = 60


class InMemoryRequestLimiter:
    """Janelas fixas de um minuto, as mesmas para todas as chaves.

    A janela única é o que limita a memória: na virada, a contagem inteira é descartada, e nada
    precisa varrer chave velha.
    """

    def __init__(self, monotonic: Callable[[], float] = time.monotonic) -> None:
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._window = -1
        self._hits: Counter[str] = Counter()

    def hit(self, key: str, *, limit: int) -> int | None:
        """L-RL1 e L-RL2."""
        with self._lock:
            now = self._monotonic()
            window = math.floor(now / WINDOW_SECONDS)
            if window != self._window:
                self._window = window
                self._hits.clear()
            if self._hits[key] < limit:
                self._hits[key] += 1
                return None
            return max(1, math.ceil((window + 1) * WINDOW_SECONDS - now))
