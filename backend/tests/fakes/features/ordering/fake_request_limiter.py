"""Fake de `RequestLimiter`: a janela só vira quando o teste chama `reset`."""

from collections import Counter

from restaurant_hub.features.ordering.application.ports.out.request_limiter import RequestLimiter

RETRY_AFTER = 30


class FakeRequestLimiter:
    """Conta por chave, e deixa as contagens à vista em `hits`."""

    def __init__(self) -> None:
        self.hits: Counter[str] = Counter()

    def hit(self, key: str, *, limit: int) -> int | None:
        self.hits[key] += 1
        return None if self.hits[key] <= limit else RETRY_AFTER

    def reset(self) -> None:
        """Um minuto novo."""
        self.hits.clear()


_conforms: RequestLimiter = FakeRequestLimiter()
