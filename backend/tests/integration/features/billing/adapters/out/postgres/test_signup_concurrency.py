"""Pedidos de cadastro ao mesmo tempo não passam do limite (L-SG1), com threads no Postgres."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import Engine, func, select

from restaurant_hub.features.billing.adapters.out.postgres.signup_repository import (
    PostgresSignupRepository,
)
from restaurant_hub.features.billing.adapters.out.postgres.tables import signup_attempts, signups
from restaurant_hub.features.billing.domain.value_objects.signup_limits import (
    SIGNUP_WINDOW,
    SignupLimits,
)
from tests.contract.features.billing.test_signup_repository_laws import signup

pytestmark = pytest.mark.integration

_PEDIDOS = 12


@pytest.mark.parametrize(
    ("limites", "aceitos"),
    [(SignupLimits(3, 100, SIGNUP_WINDOW), 3), (SignupLimits(100, 2, SIGNUP_WINDOW), 2)],
)
def test_a_rajada_para_no_limite(banco_limpo: Engine, limites: SignupLimits, aceitos: int) -> None:
    repository = PostgresSignupRepository(banco_limpo)

    with ThreadPoolExecutor(_PEDIDOS) as pool:
        futuros = [
            pool.submit(repository.register, signup(n), origin="10.0.0.1", limits=limites)
            for n in range(_PEDIDOS)
        ]
        respostas = [futuro.result(timeout=30) for futuro in futuros]

    assert sum(respostas) == aceitos
    with banco_limpo.connect() as conexao:
        totais = [
            conexao.execute(select(func.count()).select_from(tabela)).scalar_one()
            for tabela in (signups, signup_attempts)
        ]
    assert totais == [aceitos, 2 * aceitos]
