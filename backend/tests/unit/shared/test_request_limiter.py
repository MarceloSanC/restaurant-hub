"""A contagem das rotas sem login: as leis L-RL1 e L-RL2 e o endereço que se conta."""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from restaurant_hub.shared.application.network_origin import network_origin
from restaurant_hub.shared.application.ports.out.request_limiter import RequestLimiter
from restaurant_hub.shared.infrastructure.limits.in_memory_request_limiter import (
    InMemoryRequestLimiter,
)

pytestmark = pytest.mark.unit


def _limiter(now: list[float]) -> InMemoryRequestLimiter:
    """O limitador sobre um relógio que o teste adianta."""
    return InMemoryRequestLimiter(monotonic=lambda: now[0])


def test_l_rl1_cada_chave_tem_o_seu_limite_e_o_minuto_novo_zera() -> None:
    now = [120.0]
    limiter: RequestLimiter = _limiter(now)

    assert [limiter.hit("a", limit=2) for _ in range(3)] == [None, None, 60]
    assert limiter.hit("b", limit=2) is None
    now[0] = 179.9
    assert limiter.hit("a", limit=2) == 1
    now[0] = 180.0
    assert limiter.hit("a", limit=2) is None


def test_l_rl2_diz_em_quantos_segundos_a_contagem_recomeca() -> None:
    now = [61.5]
    limiter = _limiter(now)
    limiter.hit("a", limit=1)

    assert limiter.hit("a", limit=1) == 59  # noqa: PLR2004 — faltam 58,5 s, para cima
    now[0] = 119.999
    assert limiter.hit("a", limit=1) == 1


def test_as_chaves_do_minuto_que_passou_nao_ficam_na_memoria() -> None:
    now = [0.0]
    limiter = _limiter(now)
    for number in range(100):
        limiter.hit(f"origin:{number}", limit=5)
    now[0] = 60.0
    limiter.hit("nova", limit=5)

    assert set(limiter._hits) == {"nova"}


def test_l_rl1_requisicoes_juntas_nao_passam_do_limite() -> None:
    limiter = _limiter([0.0])
    start = threading.Barrier(8)

    def many(_: int) -> int:
        start.wait(timeout=10)
        return sum(limiter.hit("a", limit=1000) is None for _ in range(500))

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(many, range(8))) == 1000  # noqa: PLR2004


@pytest.mark.parametrize(
    ("host", "counted_as"),
    [
        ("203.0.113.7", "203.0.113.7"),
        ("::ffff:203.0.113.7", "203.0.113.7"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),
        ("2001:db8:1:3::1", "2001:db8:1:3::/64"),
        ("fe80::1%eth0", "fe80::/64"),
        ("testclient", "testclient"),
        (None, "unknown"),
    ],
)
def test_a_origem_ipv6_e_a_rede_do_assinante(host: str | None, counted_as: str) -> None:
    assert network_origin(host) == counted_as
