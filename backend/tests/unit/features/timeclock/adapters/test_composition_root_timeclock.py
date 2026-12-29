"""O wiring de timeclock: um engine, um guard, uma configuração e a borda."""

import inspect
import json
import pathlib

import pytest

from restaurant_hub.composition_root import (
    ApplicationDependencies,
    build_http_wiring,
    wire_dependencies,
)
from restaurant_hub.features.timeclock.adapters.inbound.http import dependencies, router
from restaurant_hub.features.timeclock.adapters.inbound.http.error_handlers import (
    register_timeclock_error_handlers,
)
from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_time_record_source import (
    RhidTimeRecordSource,
)
from restaurant_hub.features.timeclock.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.shared.infrastructure.config.settings import Settings

pytestmark = pytest.mark.unit

_PREFIX = "timeclock_"
_USE_CASES = (
    pathlib.Path(__file__).resolve().parents[5]
    / "src/restaurant_hub/features/timeclock/application/use_cases"
)
_SOURCE = {
    "tenant_id": "t1",
    "unit_id": "u1",
    "source_id": "clock-1",
    "name": "Entrada",
    "email": "operador@exemplo.test",
    "password": "senha",
    "equipment_id": 7,
}


@pytest.fixture(scope="module")
def deps() -> ApplicationDependencies:
    """O grafo real, sem banco no ar: `create_engine` não abre conexão."""
    return wire_dependencies(Settings(_env_file=None))  # type: ignore[call-arg]


def _names() -> set[str]:
    return {path.stem for path in _USE_CASES.glob("*.py") if not path.stem.startswith("_")}


def test_um_campo_por_use_case_e_o_guard() -> None:
    fields = {f for f in ApplicationDependencies.__dataclass_fields__ if f.startswith(_PREFIX)}

    assert fields == {f"{_PREFIX}{name}" for name in _names() | {"access_guard"}}


def test_os_use_cases_partilham_os_adapters_e_o_engine(deps: ApplicationDependencies) -> None:
    use_cases = [getattr(deps, f"{_PREFIX}{name}") for name in _names()]
    shared = {
        attribute: {id(vars(u)[attribute]) for u in use_cases if attribute in vars(u)}
        for u in use_cases
        for attribute in vars(u)
    }

    assert {attribute for attribute, ids in shared.items() if len(ids) != 1} == set()
    report = deps.timeclock_get_attendance
    engines = {
        id(vars(repository)["_engine"])
        for repository in (report._records, report._links, report._config)
    }
    schedule = report._schedule._facade._schedules  # type: ignore[attr-defined]
    staff = report._staff._facade._employees  # type: ignore[attr-defined]
    assert engines == {id(schedule._engine)} == {id(staff._engine)}


def test_a_decisao_de_acesso_e_a_mesma_dos_outros_bcs(deps: ApplicationDependencies) -> None:
    ours, theirs = deps.timeclock_access_guard, deps.scheduling_access_guard

    assert isinstance(ours, LocalAccessGuard)
    assert ours._access._authorize_action is theirs._access._authorize_action  # type: ignore[attr-defined]
    assert ours._authenticate_request == theirs._authenticate_request  # type: ignore[attr-defined]


def test_o_adapter_resolve_a_fonte_pelo_mesmo_catalogo(deps: ApplicationDependencies) -> None:
    sync = deps.timeclock_sync_time_records

    assert isinstance(sync._source, RhidTimeRecordSource)
    assert sync._source._resolve_config == sync._catalog.resolve  # type: ignore[attr-defined]


def test_o_relogio_fora_do_ar_responde_dentro_do_tempo_de_uma_requisicao(
    deps: ApplicationDependencies,
) -> None:
    """Cada tentativa espera o prazo inteiro: o produto é o que a pessoa espera na tela."""
    client = deps.timeclock_sync_time_records._source._client  # type: ignore[attr-defined]

    assert client._timeout * client._attempts <= 45  # noqa: PLR2004


def test_o_router_e_o_mapa_de_erros_estao_montados(deps: ApplicationDependencies) -> None:
    wiring = build_http_wiring(deps)

    assert router.router in wiring.routers
    assert register_timeclock_error_handlers in wiring.register_error_handlers


def test_todo_provedor_da_borda_tem_o_seu_objeto(deps: ApplicationDependencies) -> None:
    overrides = build_http_wiring(deps).dependency_overrides
    providers = {
        name.removeprefix("_get_"): provider
        for name, provider in inspect.getmembers(router, inspect.isfunction)
        if name.startswith("_get_")
    }

    assert set(providers) == _names()
    for name, provider in providers.items():
        with pytest.raises(RuntimeError, match=f"{_PREFIX}{name}"):
            provider()
        assert overrides[provider]() is getattr(deps, f"{_PREFIX}{name}")
    with pytest.raises(RuntimeError, match="timeclock_access_guard"):
        dependencies.get_access_guard()
    assert overrides[dependencies.get_access_guard]() is deps.timeclock_access_guard


@pytest.mark.parametrize("key", ["", "curta"])
def test_relogio_declarado_sem_chave_boa_para_o_boot(
    monkeypatch: pytest.MonkeyPatch, key: str
) -> None:
    monkeypatch.setenv("TIMECLOCK_SOURCES", json.dumps([_SOURCE]))
    monkeypatch.setenv("TIMECLOCK_PERSON_KEY", key)

    with pytest.raises(ValueError, match="32 bytes"):
        wire_dependencies(Settings(_env_file=None))  # type: ignore[call-arg]
