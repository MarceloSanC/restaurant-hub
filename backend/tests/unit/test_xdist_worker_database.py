"""Sob o pytest-xdist, cada worker ganha um banco próprio — issue #168.

O xdist põe o `worker_id` do worker em `PYTEST_XDIST_WORKER` (`gw0`, `gw1`, ...);
no processo controlador e na suíte sem `-n` a variável não existe, e a suíte segue
no banco que a guarda conferiu. A prova com dois workers de verdade, contra o
Postgres, está em `tests/integration/test_xdist_worker_database.py`.
"""

import pytest
from sqlalchemy import make_url

from tests.conftest import XDIST_WORKER_ENV, xdist_worker_database_url

pytestmark = pytest.mark.unit

_BASE = "postgresql+psycopg://user:pass@localhost:5433/restaurant_hub"


def test_a_variavel_e_a_que_o_xdist_preenche() -> None:
    assert XDIST_WORKER_ENV == "PYTEST_XDIST_WORKER"


def test_fora_do_xdist_a_suite_fica_no_banco_da_guarda() -> None:
    assert xdist_worker_database_url(_BASE, "") is None


def test_sob_o_xdist_o_banco_e_o_do_worker() -> None:
    url = xdist_worker_database_url(_BASE, "gw3")

    assert url is not None
    assert make_url(url).database == "restaurant_hub_xdist_gw3"


def test_dois_workers_nunca_dividem_banco() -> None:
    assert xdist_worker_database_url(_BASE, "gw0") != xdist_worker_database_url(_BASE, "gw1")


def test_so_o_nome_do_banco_muda() -> None:
    """Host, porta e credenciais são os da URL que a guarda conferiu (porta da worktree)."""
    url = xdist_worker_database_url(_BASE, "gw0")
    assert url is not None

    base, worker = make_url(_BASE), make_url(url)
    assert worker.set(database=base.database) == base
    assert worker.password == "pass"
