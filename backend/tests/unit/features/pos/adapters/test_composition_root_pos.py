"""O wiring de pos: um engine, um guard, e todo provedor da borda conectado."""

import inspect
import pathlib

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from restaurant_hub.composition_root import (
    ApplicationDependencies,
    build_http_wiring,
    wire_dependencies,
)
from restaurant_hub.features.pos.adapters.inbound.http import dependencies, router
from restaurant_hub.features.pos.adapters.inbound.http.error_handlers import (
    register_pos_error_handlers,
)
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_client import (
    EYEMOBILE_BASE_URL,
)
from restaurant_hub.features.pos.adapters.out.identity.local_access_guard import LocalAccessGuard
from restaurant_hub.features.pos.adapters.out.postgres.sales_day_repository import (
    PostgresSalesDayRepository,
)
from restaurant_hub.shared.infrastructure.config.settings import Settings

pytestmark = pytest.mark.unit

_PREFIX = "pos_"
_USE_CASES = (
    pathlib.Path(__file__).resolve().parents[5]
    / "src/restaurant_hub/features/pos/application/use_cases"
)
# Os dois do comando agendado (ADR 10.4.0001); o primeiro roda antes de haver ator.
_WITHOUT_GUARD = {"list_linked_units"}
_WITHOUT_ROUTE = {"list_linked_units", "sync_recent_sales"}


@pytest.fixture(scope="module")
def deps() -> ApplicationDependencies:
    """O grafo real, sem banco no ar: `create_engine` não abre conexão."""
    return wire_dependencies(Settings(_env_file=None))  # type: ignore[call-arg]


def _names() -> set[str]:
    return {path.stem for path in _USE_CASES.glob("*.py") if not path.stem.startswith("_")}


def test_um_campo_por_use_case_e_o_guard() -> None:
    fields = {f for f in ApplicationDependencies.__dataclass_fields__ if f.startswith(_PREFIX)}

    assert fields == {f"{_PREFIX}{name}" for name in _names() | {"access_guard"}}


def test_os_use_cases_partilham_o_repositorio_e_o_guard(deps: ApplicationDependencies) -> None:
    use_cases = [getattr(deps, f"{_PREFIX}{name}") for name in _names()]
    sales = deps.pos_import_sales_file._sales
    shared = {
        name: {id(vars(case)[name]) for case in use_cases if name in vars(case)}
        for name in ("_sales", "_credentials", "_links", "_feed", "_guard")
    }

    assert isinstance(sales, PostgresSalesDayRepository)
    assert sales._engine is deps.inventory_record_count._entries._engine  # type: ignore[attr-defined]
    assert shared["_sales"] == {id(sales)}
    assert shared["_guard"] == {id(deps.pos_access_guard)}
    assert {
        name for name in _names() if "_guard" not in vars(getattr(deps, f"{_PREFIX}{name}"))
    } == _WITHOUT_GUARD
    assert {name: len(found) for name, found in shared.items()} == dict.fromkeys(shared, 1)


def test_a_ligacao_usa_o_endereco_e_as_chaves_da_configuracao() -> None:
    key = Fernet.generate_key().decode()
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        eyemobile_base_url="http://127.0.0.1:9/v1",
        pos_credential_keys=SecretStr(f"2026:{key}"),
    )
    sync = wire_dependencies(settings).pos_sync_sales

    assert sync._feed._client.base_url == "http://127.0.0.1:9/v1"  # type: ignore[attr-defined]
    assert set(sync._credentials._cipher._keys) == {"2026"}  # type: ignore[attr-defined]
    assert key not in repr(settings)


def test_a_chave_de_cifragem_malformada_derruba_o_boot_sem_aparecer() -> None:
    settings = Settings(_env_file=None, pos_credential_keys=SecretStr("2026:nao-e-chave"))  # type: ignore[call-arg]

    with pytest.raises(ValueError, match="POS_CREDENTIAL_KEYS") as excinfo:
        wire_dependencies(settings)
    assert "nao-e-chave" not in str(excinfo.value)


def test_o_endereco_padrao_e_o_da_especificacao(deps: ApplicationDependencies) -> None:
    assert deps.pos_sync_sales._feed._client.base_url == EYEMOBILE_BASE_URL  # type: ignore[attr-defined]


def test_a_decisao_de_acesso_e_a_mesma_dos_outros_bcs(deps: ApplicationDependencies) -> None:
    ours, theirs = deps.pos_access_guard, deps.scheduling_access_guard

    assert isinstance(ours, LocalAccessGuard)
    assert ours._access._authorize_action is theirs._access._authorize_action  # type: ignore[attr-defined]
    assert ours._authenticate_request == theirs._authenticate_request  # type: ignore[attr-defined]


def test_o_router_e_o_mapa_de_erros_estao_montados(deps: ApplicationDependencies) -> None:
    wiring = build_http_wiring(deps)

    assert router.router in wiring.routers
    assert register_pos_error_handlers in wiring.register_error_handlers


def test_todo_provedor_da_borda_tem_o_seu_objeto(deps: ApplicationDependencies) -> None:
    overrides = build_http_wiring(deps).dependency_overrides
    providers = {
        name.removeprefix("_get_"): provider
        for name, provider in inspect.getmembers(router, inspect.isfunction)
        if name.startswith("_get_")
    }

    assert set(providers) == _names() - _WITHOUT_ROUTE
    for name, provider in providers.items():
        with pytest.raises(RuntimeError, match=f"{_PREFIX}{name}"):
            provider()
        assert overrides[provider]() is getattr(deps, f"{_PREFIX}{name}")
    with pytest.raises(RuntimeError, match="pos_access_guard"):
        dependencies.get_access_guard()
    assert overrides[dependencies.get_access_guard]() is deps.pos_access_guard
