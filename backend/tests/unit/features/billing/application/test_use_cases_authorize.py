"""A application de billing nega sozinha — propriedade sobre a pasta (ADR 0.0.0020)."""

import ast
import inspect
import pkgutil
import textwrap
from collections.abc import Callable
from decimal import Decimal

import pytest

from restaurant_hub.features.billing.application import use_cases as pacote
from restaurant_hub.features.billing.application.dtos.commands import RecordPaymentCommand
from restaurant_hub.features.billing.application.dtos.queries import (
    GetSubscriptionQuery,
    ListSubscriptionsQuery,
)
from restaurant_hub.features.billing.application.use_cases.get_subscription import (
    GetSubscriptionUseCase,
)
from restaurant_hub.features.billing.application.use_cases.issue_charge import IssueChargeUseCase
from restaurant_hub.features.billing.application.use_cases.list_subscriptions import (
    ListSubscriptionsUseCase,
)
from restaurant_hub.features.billing.application.use_cases.record_payment import (
    RecordPaymentUseCase,
)
from tests.unit.features.billing.application.support import HOJE, T1, World

pytestmark = pytest.mark.unit


def _pagamento(ator: object) -> RecordPaymentCommand:
    return RecordPaymentCommand(ator, T1, HOJE, Decimal(20), HOJE)


_DONO = "authorize_tenant(manage_tenant,t1)"
_PLATAFORMA = "authorize_platform"

# Use case → a classe, a chamada e a autorização que ele pede.
_CENARIOS: dict[str, tuple[type, Callable[[World, object], object], str]] = {
    "get_subscription": (
        GetSubscriptionUseCase,
        lambda w, ator: w.get.execute(GetSubscriptionQuery(ator, T1)),
        _DONO,
    ),
    "list_subscriptions": (
        ListSubscriptionsUseCase,
        lambda w, ator: w.list.execute(ListSubscriptionsQuery(ator)),
        _PLATAFORMA,
    ),
    "record_payment": (
        RecordPaymentUseCase,
        lambda w, ator: w.record.execute(_pagamento(ator)),
        _PLATAFORMA,
    ),
    # Stage 13.3
    "issue_charge": (IssueChargeUseCase, lambda w, ator: w.charge(by=ator), _DONO),
}
# Os use cases sem ator, cada um com a razão (ADR 0.0.0020: exclusão nomeada, nunca omissão).
_EXCLUSOES = {
    "request_signup": "público por desenho: cria só um cadastro pendente (ADR 13.5.0002)",
    "confirm_signup": "o link que chegou ao e-mail do dono é a autoridade (ADR 13.5.0001)",
    "get_signup_availability": "a tela de quem ainda não tem conta pergunta (ADR 0.0.0038)",
    # Quem avisa é o provedor, autenticado na borda, e o aviso só diz qual cobrança conferir.
    "handle_payment_notice": "o aviso é do provedor, conferido com ele (ADR 13.3.0002)",
}


def test_a_tabela_e_a_pasta() -> None:
    modulos = {m.name for m in pkgutil.iter_modules(pacote.__path__) if not m.name.startswith("_")}
    assert set(_CENARIOS).isdisjoint(_EXCLUSOES)
    assert set(_CENARIOS) | set(_EXCLUSOES) == modulos


@pytest.mark.parametrize("nome", _CENARIOS)
def test_quem_nao_pode_e_negado_e_nada_acontece(nome: str) -> None:
    """O dono não alcança a plataforma, nem para o próprio restaurante; o admin não é dono."""
    world = World()
    _, chamar, pedida = _CENARIOS[nome]
    negados = [world.other_owner, world.admin if pedida == _DONO else world.owner, object()]
    for ator in negados:
        with pytest.raises(Exception) as excinfo:
            chamar(world, ator)
        assert excinfo.value is world.guard.authorization_error
    assert (world.subscriptions.calls, world.restaurants.calls) == ([], [])
    assert (world.provider.calls, world.charges.charges) == ([], {})


@pytest.mark.parametrize("nome", _CENARIOS)
def test_quem_pode_e_autorizado_uma_vez_sobre_o_alvo_do_command(nome: str) -> None:
    world = World()
    _, chamar, pedida = _CENARIOS[nome]
    chamar(world, world.owner if pedida == _DONO else world.admin)
    assert world.guard.calls == [pedida]


@pytest.mark.parametrize("nome", _CENARIOS)
def test_a_primeira_instrucao_e_a_autorizacao(nome: str) -> None:
    classe, _, pedida = _CENARIOS[nome]
    fonte = textwrap.dedent(inspect.getsource(classe.execute))  # type: ignore[attr-defined]
    funcao = ast.parse(fonte).body[0]
    assert isinstance(funcao, ast.FunctionDef)
    primeira = funcao.body[1]  # a 0 é o docstring
    assert isinstance(primeira, ast.Expr | ast.Assign)
    assert ast.unparse(primeira.value).startswith(f"self._guard.{pedida.partition('(')[0]}(")


def test_o_ator_nao_aparece_no_repr() -> None:
    comandos = (
        _pagamento("segredo"),
        GetSubscriptionQuery("segredo", T1),
        ListSubscriptionsQuery("segredo"),
    )
    assert all("segredo" not in repr(c) for c in comandos)
