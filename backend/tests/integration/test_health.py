"""`GET /health` pela app real, com o banco no ar e fora dele (issue #329)."""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.http.app import create_app

pytestmark = pytest.mark.integration


def test_banco_no_ar_responde_200(engine: Engine, database_url: str) -> None:
    response = TestClient(create_app(Settings(database_url=database_url))).get("/health")

    assert (response.status_code, response.json()) == (200, {"status": "ok"})


def test_banco_fora_do_ar_responde_503_sem_detalhe(caplog: pytest.LogCaptureFixture) -> None:
    """A causa vai para o log, sem a senha; o corpo não a menciona."""
    settings = Settings(database_url="postgresql+psycopg://ops:segredo@127.0.0.1:1/x")

    with caplog.at_level(logging.WARNING):
        response = TestClient(create_app(settings)).get("/health")

    assert (response.status_code, response.json()) == (503, {"status": "unavailable"})
    assert "banco inacessível" in caplog.text
    assert "segredo" not in caplog.text
