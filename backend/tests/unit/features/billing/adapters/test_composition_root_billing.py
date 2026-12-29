"""O wiring de billing: um engine, um guard, o plano da configuração e todo provedor conectado."""

import inspect
import pathlib
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from restaurant_hub.composition_root import (
    ApplicationDependencies,
    build_http_wiring,
    wire_dependencies,
)
from restaurant_hub.features.billing.adapters.inbound.http import (
    dependencies,
    payment_router,
    router,
)
from restaurant_hub.features.billing.adapters.inbound.http.error_handlers import (
    register_billing_error_handlers,
)
from restaurant_hub.features.billing.adapters.out.asaas.asaas_payment_provider import (
    AsaasPaymentProvider,
)
from restaurant_hub.features.billing.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.billing.adapters.out.identity.local_restaurant_directory import (
    LocalRestaurantDirectory,
)
from restaurant_hub.features.billing.adapters.out.postgres.charge_repository import (
    PostgresChargeRepository,
)
from restaurant_hub.features.billing.adapters.out.postgres.subscription_repository import (
    PostgresSubscriptionRepository,
)
from restaurant_hub.features.billing.domain.exceptions.errors import (
    InvalidMoneyError,
    InvalidPlanError,
)
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from restaurant_hub.shared.infrastructure.config.settings import Settings

pytestmark = pytest.mark.unit

_PREFIX = "billing_"
_CREDENCIAL = {"asaas_api_key": "$aact_hmlg_0123456789", "asaas_webhook_token": "t" * 32}
_AVISO = "/webhooks/asaas"
# O aviso não tem ator, nem existe sem credencial.
_SO_COM_CREDENCIAL = {"handle_payment_notice"}
_USE_CASES = (
    pathlib.Path(__file__).resolve().parents[5]
    / "src/restaurant_hub/features/billing/application/use_cases"
)


def _wire(settings: dict[str, Any]) -> ApplicationDependencies:
    """O grafo real, sem banco no ar: `create_engine` não abre conexão."""
    return wire_dependencies(Settings(_env_file=None, **settings))  # type: ignore[call-arg]


@pytest.fixture(scope="module")
def deps() -> ApplicationDependencies:
    return _wire({})


@pytest.fixture(scope="module")
def online() -> ApplicationDependencies:
    """O mesmo grafo, com a credencial do provedor de pagamento."""
    return _wire(_CREDENCIAL)


def _names() -> set[str]:
    return {path.stem for path in _USE_CASES.glob("*.py") if not path.stem.startswith("_")}


def test_um_campo_por_use_case_e_os_dois_guards() -> None:
    fields = {f for f in ApplicationDependencies.__dataclass_fields__ if f.startswith(_PREFIX)}

    assert fields == {
        f"{_PREFIX}{name}" for name in _names() | {"access_guard", "notice_authenticator"}
    }


def test_os_use_cases_partilham_os_adapters_e_o_guard(deps: ApplicationDependencies) -> None:
    use_cases = [getattr(deps, f"{_PREFIX}{name}") for name in _names() - _SO_COM_CREDENCIAL]
    one = deps.billing_get_subscription

    assert isinstance(one._subscriptions, PostgresSubscriptionRepository)
    assert isinstance(one._restaurants, LocalRestaurantDirectory)
    assert one._subscriptions._engine is deps.inventory_list_stock._entries._engine  # type: ignore[attr-defined]
    for name in ("_subscriptions", "_restaurants", "_plan", "_clock"):
        assert {id(getattr(u, name)) for u in use_cases} == {id(getattr(one, name))}
    assert {id(u._guard) for u in use_cases} == {id(deps.billing_access_guard)}


def test_a_decisao_de_acesso_e_a_mesma_dos_outros_bcs(deps: ApplicationDependencies) -> None:
    ours, theirs = deps.billing_access_guard, deps.scheduling_access_guard

    assert isinstance(ours, LocalAccessGuard)
    assert ours._access._authorize_action is theirs._access._authorize_action  # type: ignore[attr-defined]
    assert ours._authenticate_request == theirs._authenticate_request  # type: ignore[attr-defined]


def test_o_plano_vem_da_configuracao(deps: ApplicationDependencies) -> None:
    configured = _wire(
        {
            "billing_unit_price": Decimal("12.5"),
            "billing_trial_days": 30,
            "billing_overdue_grace_days": 3,
        }
    )

    assert deps.billing_get_subscription._plan == Plan(None, trial_days=14, overdue_grace_days=7)
    assert configured.billing_get_subscription._plan == Plan(
        Money(Decimal("12.50")), trial_days=30, overdue_grace_days=3
    )


@pytest.mark.parametrize(
    ("settings", "error"),
    [
        ({"billing_unit_price": Decimal(0)}, InvalidMoneyError),
        ({"billing_trial_days": 0}, InvalidPlanError),
        ({"billing_overdue_grace_days": -1}, InvalidPlanError),
    ],
)
def test_plano_impossivel_impede_o_boot(settings: dict[str, Any], error: type[Exception]) -> None:
    with pytest.raises(error):
        _wire(settings)


def _paths(deps: ApplicationDependencies) -> set[str]:
    return {route.path for r in build_http_wiring(deps).routers for route in r.routes}  # type: ignore[attr-defined]


def test_os_routers_e_o_mapa_de_erros_estao_montados(deps: ApplicationDependencies) -> None:
    wiring = build_http_wiring(deps)

    assert {id(router.router), id(payment_router.router)} <= {id(r) for r in wiring.routers}
    assert register_billing_error_handlers in wiring.register_error_handlers


def test_sem_credencial_nao_ha_provedor_nem_rota_de_aviso(deps: ApplicationDependencies) -> None:
    assert deps.billing_issue_charge._provider is None
    assert (deps.billing_handle_payment_notice, deps.billing_notice_authenticator) == (None, None)
    assert "/subscription/charges" in _paths(deps)
    assert _AVISO not in _paths(deps)


def test_com_credencial_o_pedido_e_o_aviso_usam_o_mesmo_provedor(
    online: ApplicationDependencies,
) -> None:
    issue, notice = online.billing_issue_charge, online.billing_handle_payment_notice

    assert _AVISO in _paths(online)
    assert notice is not None
    assert isinstance(issue._provider, AsaasPaymentProvider)
    assert isinstance(issue._charges, PostgresChargeRepository)
    assert issue._charges._engine is online.billing_get_subscription._subscriptions._engine  # type: ignore[attr-defined]
    for name in ("_provider", "_charges", "_plan", "_clock"):
        assert getattr(notice, name) is getattr(issue, name)
    assert online.billing_notice_authenticator is not None
    assert online.billing_notice_authenticator.accepts("t" * 32)


def test_o_grafo_nao_mostra_a_credencial(online: ApplicationDependencies) -> None:
    assert not any(secret in repr(online) for secret in _CREDENCIAL.values())


def test_todo_provedor_da_borda_tem_o_seu_objeto(online: ApplicationDependencies) -> None:
    overrides = build_http_wiring(online).dependency_overrides
    providers: dict[str, Callable[[], object]] = {
        name.removeprefix("_get_"): provider
        for module in (router, payment_router)
        for name, provider in inspect.getmembers(module, inspect.isfunction)
        if name.startswith("_get_")
    }

    assert set(providers) == _names()
    providers |= {
        "access_guard": dependencies.get_access_guard,
        "notice_authenticator": payment_router.get_notice_authenticator,
    }
    for name, provider in providers.items():
        with pytest.raises(RuntimeError, match=f"{_PREFIX}{name}"):
            provider()
        assert overrides[provider]() is getattr(online, f"{_PREFIX}{name}")
