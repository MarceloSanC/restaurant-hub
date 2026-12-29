"""O limite de tentativas nos testes que não são sobre ele."""

from typing import Final

from restaurant_hub.features.identity.application.use_cases._attempt_limit import (
    AttemptGate,
    AttemptLimits,
)
from tests.fakes.shared.fake_request_limiter import FakeRequestLimiter

ORIGIN: Final = "203.0.113.7"


def open_gate() -> AttemptGate:
    """Um limite que nenhum teste alcança."""
    return AttemptGate(FakeRequestLimiter(), AttemptLimits(per_origin=10_000, per_account=10_000))
