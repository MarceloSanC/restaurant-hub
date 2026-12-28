"""`GET /health`: o processo atende e o banco responde (issue #329, ADR 0.0.0033).

A rota é pública e mora na raiz, fora do `/api/v1`: quem a chama é o monitor de
uptime ou o balanceador, sem credencial. Por isso o corpo tem um campo só, sem
versão, host nem mensagem de erro; a causa da falha fica no log do servidor.
"""

from collections.abc import Callable
from http import HTTPStatus
from typing import Literal

from anyio import CapacityLimiter, move_on_after, to_thread
from fastapi import APIRouter, Response
from pydantic import BaseModel

# Teto da resposta, com folga sobre o `connect_timeout` de 2 s da sonda, que a
# libpq aplica por endereço (`localhost` tem dois) e não cobre a consulta ao DNS.
HEALTH_TIMEOUT_SECONDS = 3.0


class HealthResponse(BaseModel):
    """Estado da aplicação, sem detalhe interno."""

    status: Literal["ok", "unavailable"]


def build_health_router(
    is_database_reachable: Callable[[], bool],
    *,
    timeout_seconds: float = HEALTH_TIMEOUT_SECONDS,
) -> APIRouter:
    """Monta a rota sobre a sonda do banco.

    Uma sonda por vez: a rota é pública e cada chamada abre uma conexão, então sem
    o limite uma rajada anônima esgotaria as conexões do Postgres. O limite próprio
    também mantém a rota fora do pool de threads dos demais handlers.
    """
    router = APIRouter(tags=["health"])
    one_probe_at_a_time = CapacityLimiter(1)

    @router.get(
        "/health",
        summary="Saúde da aplicação",
        responses={HTTPStatus.SERVICE_UNAVAILABLE.value: {"model": HealthResponse}},
    )
    async def get_health(response: Response) -> HealthResponse:
        response.headers["Cache-Control"] = "no-store"
        reachable = False
        with move_on_after(timeout_seconds):
            reachable = await to_thread.run_sync(
                is_database_reachable, abandon_on_cancel=True, limiter=one_probe_at_a_time
            )
        if reachable:
            return HealthResponse(status="ok")
        response.status_code = HTTPStatus.SERVICE_UNAVAILABLE
        return HealthResponse(status="unavailable")

    return router
