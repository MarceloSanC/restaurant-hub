"""Os adapters sem banco: o cardápio, o módulo, o limite do minuto e o sorteio do código da mesa."""

import secrets
import threading
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from typing import cast

import pytest

from restaurant_hub.features.catalog.application.facade import (
    CatalogMenuGroup,
    CatalogMenuProduct,
    CatalogProduct,
    CatalogReadFacade,
)
from restaurant_hub.features.identity.application.facade import IdentityModuleFacade
from restaurant_hub.features.identity.application.use_cases.read_module_settings import (
    ReadModuleSettingsUseCase,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId
from restaurant_hub.features.identity.domain.value_objects.module_settings import ModuleSettings
from restaurant_hub.features.ordering.adapters.out.catalog.local_menu import LocalMenu
from restaurant_hub.features.ordering.adapters.out.catalog.local_product_codes import (
    LocalProductCodes,
)
from restaurant_hub.features.ordering.adapters.out.identity.local_module_switch import (
    LocalModuleSwitch,
)
from restaurant_hub.features.ordering.adapters.out.limits.in_memory_request_limiter import (
    InMemoryRequestLimiter,
)
from restaurant_hub.features.ordering.adapters.out.pos.local_till import LocalTill
from restaurant_hub.features.ordering.adapters.out.security.random_table_code_generator import (
    RandomTableCodeGenerator,
)
from restaurant_hub.features.ordering.application.ports.out.menu import (
    Menu,
    MenuGroup,
    MenuProduct,
)
from restaurant_hub.features.ordering.application.ports.out.module_switch import ModuleSwitch
from restaurant_hub.features.ordering.application.ports.out.request_limiter import RequestLimiter
from restaurant_hub.features.ordering.application.ports.out.table_code_generator import (
    TableCodeGenerator,
)
from restaurant_hub.features.ordering.application.ports.out.till import (
    Till,
    TillAnswer,
    TillLine,
    TillOrder,
    TillOutcome,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    OrderId,
    ProductId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.till import TillProblem
from restaurant_hub.features.pos.application.facade import (
    IntakeAnswer,
    IntakeOutcome,
    IntakeProblem,
    PosOrder,
    PosOrderFacade,
    PosOrderLine,
)
from tests.fakes.features.identity.in_memory_module_settings_repository import (
    InMemoryModuleSettingsRepository,
)

pytestmark = pytest.mark.unit


def _limiter(now: list[float]) -> InMemoryRequestLimiter:
    """O limitador sobre um relógio que o teste adianta."""
    return InMemoryRequestLimiter(monotonic=lambda: now[0])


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


def test_o_codigo_no_pdv_e_o_do_cadastro_e_quem_nao_tem_fica_de_fora() -> None:
    asked: list[tuple[str, frozenset[str]]] = []

    class _Facade:
        def list_products(self, tenant_id: str, ids: frozenset[str]) -> tuple[CatalogProduct, ...]:
            asked.append((tenant_id, ids))
            return (_product("p1", "PDV-1", active=False), _product("p2", None))

    codes = LocalProductCodes(cast("CatalogReadFacade", _Facade()))
    wanted = frozenset({ProductId("p1"), ProductId("p2")})

    assert codes.read(TenantId("t1"), wanted) == {"p1": "PDV-1"}
    assert asked == [("t1", wanted)]


class _PosFacade:
    """A fachada de pos que responde `answer` e guarda o que recebeu."""

    def __init__(self, answer: IntakeAnswer) -> None:
        self.answer = answer
        self.received: list[tuple[str, str, PosOrder]] = []

    def takes_orders(self, tenant_id: str, unit_id: str) -> bool:
        return (tenant_id, unit_id) == ("t1", "u1")

    def send_order(self, tenant_id: str, unit_id: str, order: PosOrder) -> IntakeAnswer:
        self.received.append((tenant_id, unit_id, order))
        return self.answer


def test_l_tl1_a_ligacao_e_a_da_fachada_de_pos() -> None:
    facade = _PosFacade(IntakeAnswer(IntakeOutcome.ACCEPTED))
    till: Till = LocalTill(cast("PosOrderFacade", facade))

    assert till.is_connected(TenantId("t1"), UnitId("u1"))
    assert not till.is_connected(TenantId("t1"), UnitId("u2"))
    assert facade.received == []


def test_l_tl2_o_pedido_vai_com_a_mesa_o_codigo_e_o_preco() -> None:
    facade = _PosFacade(IntakeAnswer(IntakeOutcome.ACCEPTED, pos_order_id="pdv-1"))
    order = TillOrder(OrderId("o1"), "12", (TillLine("PDV-1", Decimal("89.90"), 2),))

    answer = LocalTill(cast("PosOrderFacade", facade)).send(TenantId("t1"), UnitId("u1"), order)

    assert answer == TillAnswer(TillOutcome.ACCEPTED, till_order_id="pdv-1")
    assert facade.received == [
        ("t1", "u1", PosOrder("o1", "Mesa 12", (PosOrderLine("PDV-1", Decimal("89.90"), 2),)))
    ]


def test_l_tl3_todo_resultado_e_motivo_do_pdv_tem_o_seu_aqui() -> None:
    order = TillOrder(OrderId("o1"), "12", ())
    for outcome in IntakeOutcome:
        for problem in IntakeProblem:
            facade = _PosFacade(IntakeAnswer(outcome, problem=problem))
            till = LocalTill(cast("PosOrderFacade", facade))
            answer = till.send(TenantId("t1"), UnitId("u1"), order)
            assert (answer.outcome.name, answer.problem and answer.problem.name) == (
                outcome.name,
                problem.name,
            )
    assert {o.value for o in TillOutcome} == {o.value for o in IntakeOutcome}
    ours = {TillProblem.NO_POS_CODE, TillProblem.LATE, TillProblem.HELD}
    assert {p.value for p in set(TillProblem) - ours} == {p.value for p in IntakeProblem}


def _product(id_: str, pos_code: str | None, *, active: bool = True) -> CatalogProduct:
    return CatalogProduct(id_, f"Produto {id_}", active, pos_code)
