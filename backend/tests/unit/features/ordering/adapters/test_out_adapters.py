"""Os adapters sem banco: o cardápio, o módulo e o sorteio do código da mesa."""

import secrets
from decimal import Decimal
from typing import cast

import pytest

from restaurant_hub.features.catalog.application.facade import (
    CatalogMenuGroup,
    CatalogMenuProduct,
    CatalogReadFacade,
)
from restaurant_hub.features.identity.application.facade import IdentityModuleFacade
from restaurant_hub.features.identity.application.use_cases.read_module_settings import (
    ReadModuleSettingsUseCase,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId
from restaurant_hub.features.identity.domain.value_objects.module_settings import ModuleSettings
from restaurant_hub.features.ordering.adapters.out.catalog.local_menu import LocalMenu
from restaurant_hub.features.ordering.adapters.out.identity.local_module_switch import (
    LocalModuleSwitch,
)
from restaurant_hub.features.ordering.adapters.out.security.random_table_code_generator import (
    RandomTableCodeGenerator,
)
from restaurant_hub.features.ordering.application.ports.out.menu import (
    Menu,
    MenuGroup,
    MenuProduct,
)
from restaurant_hub.features.ordering.application.ports.out.module_switch import ModuleSwitch
from restaurant_hub.features.ordering.application.ports.out.table_code_generator import (
    TableCodeGenerator,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    ProductId,
    TenantId,
    UnitId,
)
from tests.fakes.features.identity.in_memory_module_settings_repository import (
    InMemoryModuleSettingsRepository,
)

pytestmark = pytest.mark.unit


def test_l_mn1_o_cardapio_e_o_da_fachada_de_catalog_na_unidade_pedida() -> None:
    asked: list[tuple[str, str]] = []

    class _Facade:
        def read_unit_menu(self, tenant_id: str, unit_id: str) -> tuple[CatalogMenuGroup, ...]:
            asked.append((tenant_id, unit_id))
            return (
                CatalogMenuGroup(
                    "Pratos",
                    (
                        CatalogMenuProduct("p2", "Moqueca", "Com pirão", Decimal("89.90"), False),
                        CatalogMenuProduct("p1", "Bobó", None, Decimal("70.00"), True),
                    ),
                ),
                CatalogMenuGroup(None, ()),
            )

    menu: Menu = LocalMenu(cast("CatalogReadFacade", _Facade()))

    assert menu.read(TenantId("t1"), UnitId("u1")) == (
        MenuGroup(
            "Pratos",
            (
                MenuProduct(ProductId("p2"), "Moqueca", "Com pirão", Decimal("89.90"), False),
                MenuProduct(ProductId("p1"), "Bobó", None, Decimal("70.00"), True),
            ),
        ),
        MenuGroup(None, ()),
    )
    assert asked == [("t1", "u1")]


def test_o_modulo_e_o_de_pedidos_do_restaurante_perguntado() -> None:
    settings = InMemoryModuleSettingsRepository()
    switch: ModuleSwitch = LocalModuleSwitch(
        IdentityModuleFacade(ReadModuleSettingsUseCase(settings))
    )
    assert not switch.is_ordering_enabled(TenantId("t1"))  # nunca gravou: o default, desligado

    choices = ModuleSettings.default().choices()
    settings.save(
        RestaurantId("t1"),
        ModuleSettings.from_choices({**choices, "ordering": True}),
        expected_version=0,
    )
    assert switch.is_ordering_enabled(TenantId("t1"))
    assert not switch.is_ordering_enabled(TenantId("t2"))

    others = {**dict.fromkeys(choices, True), "ordering": False}
    settings.save(RestaurantId("t1"), ModuleSettings.from_choices(others), expected_version=1)
    assert not switch.is_ordering_enabled(TenantId("t1"))


def test_l_tc1_o_codigo_sai_do_sorteio_seguro_com_128_bits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    codes: TableCodeGenerator = RandomTableCodeGenerator()
    assert len({codes.next_code().value for _ in range(200)}) == 200  # noqa: PLR2004

    pedidos: list[int | None] = []

    def token(nbytes: int | None = None) -> str:
        pedidos.append(nbytes)
        return "k" * 22

    monkeypatch.setattr(secrets, "token_urlsafe", token)
    assert codes.next_code().value == "k" * 22
    assert pedidos == [16]
