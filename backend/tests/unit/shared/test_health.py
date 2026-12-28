"""`GET /health` (issue #329, ADR 0.0.0033): corpo fechado, 503 e teto de tempo."""

import threading
import time
from http import HTTPStatus

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from restaurant_hub.shared.infrastructure.http.health import build_health_router

pytestmark = pytest.mark.unit

# Quanto a sonda presa ficaria; a resposta tem de sair bem antes.
_STUCK_SECONDS = 10


def _client(probe: object, timeout_seconds: float = 5.0) -> TestClient:
    app = FastAPI()
    app.include_router(build_health_router(probe, timeout_seconds=timeout_seconds))  # type: ignore[arg-type]
    return TestClient(app)


@pytest.mark.parametrize(
    ("reachable", "status_code", "body"),
    [(True, 200, {"status": "ok"}), (False, 503, {"status": "unavailable"})],
)
def test_status_e_corpo_seguem_a_sonda(
    reachable: bool, status_code: int, body: dict[str, str]
) -> None:
    response = _client(lambda: reachable).get("/health")

    assert (response.status_code, response.json()) == (status_code, body)
    assert response.headers["cache-control"] == "no-store"


def test_sonda_presa_responde_503_no_teto() -> None:
    """Um banco que não responde nem recusa não pendura o monitor."""
    release = threading.Event()

    def stuck() -> bool:
        return release.wait(_STUCK_SECONDS)

    started = time.monotonic()
    try:
        response = _client(stuck, timeout_seconds=0.2).get("/health")
    finally:
        release.set()

    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert time.monotonic() - started < _STUCK_SECONDS / 2


def test_uma_sonda_por_vez() -> None:
    """A rota é pública: uma rajada não pode abrir uma conexão por pedido."""
    running = 0
    peak = 0

    def probe() -> bool:
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        time.sleep(0.02)
        running -= 1
        return True

    with _client(probe) as client:
        threads = [threading.Thread(target=client.get, args=("/health",)) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    assert peak == 1
