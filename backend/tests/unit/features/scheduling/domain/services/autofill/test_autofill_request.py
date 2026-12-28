"""Insumo do auto-preenchimento — recusa o que falta em vez de calar (fail-closed)."""

import dataclasses

import pytest

from restaurant_hub.features.scheduling.domain.exceptions.errors import (
    InvalidEvaluationInputError,
)
from restaurant_hub.features.scheduling.domain.services.autofill.autofill_request import (
    DeclaredPreference,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import EmployeeId
from tests.unit.features.scheduling.domain.services.autofill.cenario import Vaga, pedido
from tests.unit.features.scheduling.domain.services.validation.scenario import em, escala, fatos

pytestmark = pytest.mark.unit

_VAGA = Vaga("v", em(1, 10), em(1, 16))
_ANA = DeclaredPreference(EmployeeId("ana"), None)


@pytest.mark.parametrize(
    "preferencias",
    [
        (),
        (_ANA, _ANA),
        (_ANA, DeclaredPreference(EmployeeId("desligada"), None)),
        (_ANA, DeclaredPreference(EmployeeId("estranha"), None)),
        (DeclaredPreference(EmployeeId("estranha"), None),),
    ],
)
def test_pede_uma_preferencia_por_registro_ativo(
    preferencias: tuple[DeclaredPreference, ...],
) -> None:
    valido = pedido([_VAGA], [fatos("ana"), fatos("desligada", ativo=False)])

    with pytest.raises(InvalidEvaluationInputError, match="preferência"):
        dataclasses.replace(valido, preferences=preferencias)


def test_preferencia_declarada_vazia_e_recusada() -> None:
    with pytest.raises(InvalidEvaluationInputError, match="vazia"):
        DeclaredPreference(EmployeeId("ana"), frozenset())


@pytest.mark.parametrize(
    ("semana", "endereco", "motivo"),
    [
        (-7, ("t2", "u1"), "outro tenant"),
        (-7, ("t1", "u2"), "outro tenant"),
        (0, ("t1", "u1"), "não é anterior"),
        (7, ("t1", "u1"), "não é anterior"),
    ],
)
def test_historico_de_outro_lugar_ou_do_futuro_e_recusado(
    semana: int, endereco: tuple[str, str], motivo: str
) -> None:
    passada = escala([], schedule_id="h", first_day=em(semana, 0).date(), endereco=endereco)

    with pytest.raises(InvalidEvaluationInputError, match=motivo):
        pedido([_VAGA], [fatos("ana")], historico=[passada])


def test_escala_repetida_no_historico_e_recusada() -> None:
    passada = escala([], schedule_id="h", first_day=em(-7, 0).date())

    with pytest.raises(InvalidEvaluationInputError, match="repetida"):
        pedido([_VAGA], [fatos("ana")], historico=[passada, passada])
