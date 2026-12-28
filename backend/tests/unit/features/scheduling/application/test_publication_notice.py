"""Aviso por e-mail ao publicar a escala (Stage 4.6, ADR 4.6.0001; link, 4.7), sobre os fakes.

Critério da issue #307: com `notify_on_publish` ligado, publicar envia e-mail aos afetados;
desligado, não envia. "Afetado" é o registro cujos turnos nesta escala mudaram (introduzidos,
mudados ou removidos); destinatário é o afetado ativo com login do tenant. A falha do aviso
não desfaz nem recusa a publicação.
"""

import dataclasses
import logging
from datetime import timedelta

import pytest

from restaurant_hub.features.scheduling.application.dtos.commands import (
    AssignEmployee,
    ChangeDemandQuantity,
    DeclareDemand,
    DeclareWorkloadCounting,
    EnableBand,
    PublishScheduleCommand,
    RedeclareBandBreak,
    RescheduleBand,
    ScheduleOperation,
    UnassignEmployee,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_config_repository import (
    SchedulingSettings,
)
from restaurant_hub.features.scheduling.application.use_cases import (
    _publication_notice as aviso_module,
)
from restaurant_hub.features.scheduling.application.use_cases._inputs import StaffView
from restaurant_hub.features.scheduling.application.use_cases._publication_notice import (
    affected_employees,
    my_schedule_link,
    publication_notices,
)
from restaurant_hub.features.scheduling.application.use_cases.publish_schedule import (
    PublishScheduleUseCase,
)
from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.value_objects.demand_quantity import (
    DemandQuantity,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    AssignmentId,
    EmployeeId,
    ScheduleId,
    ShiftBandId,
    ShiftDemandId,
)
from restaurant_hub.features.scheduling.domain.value_objects.operational_calendar import (
    OperationalCalendar,
)
from restaurant_hub.features.scheduling.domain.value_objects.time_range import TimeRange
from restaurant_hub.features.scheduling.domain.value_objects.validation_config import (
    ValidationConfig,
)
from tests.fakes.shared.recording_email_sender import EmailSenderFailure, RecordingEmailSender
from tests.unit.features.scheduling.application.conftest import (
    COOK,
    MONDAY,
    T1,
    T2,
    U1,
    WAITER,
    World,
    at,
    blank_change,
    member,
    schedule,
)

pytestmark = pytest.mark.unit

_S1 = ScheduleId("s1")
_F1 = ShiftBandId("f1")
_COZ, _ATE = ShiftDemandId("d-coz"), ShiftDemandId("d-ate")
_A_ANA, _A_BIA = AssignmentId("a-ana"), AssignmentId("a-bia")
_ANA, _BIA = EmployeeId("ana"), EmployeeId("bia")
_EMAIL_ANA = "ana@example.com"
_BASE_URL = "https://app.exemplo.com"
# "Minha escala" na semana da escala, e não a folha de impressão: o papel funcionário não tem
# `view_schedule` (ADR 4.7.0001).
_LINK = "https://app.exemplo.com/minha-escala?semana=2026-11-02"

# Segunda 10h-16h: uma vaga de cozinheiro (Ana) e uma de atendente (Bia, sem login).
_BASE: tuple[ScheduleOperation, ...] = (
    EnableBand(_F1, TimeRange(start=at(MONDAY, 10), end=at(MONDAY, 16))),
    DeclareDemand(_COZ, _F1, COOK, DemandQuantity(1)),
    DeclareDemand(_ATE, _F1, WAITER, DemandQuantity(1)),
    AssignEmployee(_A_ANA, _COZ, _ANA),
    AssignEmployee(_A_BIA, _ATE, _BIA),
)


def _publish(world: World) -> PublishScheduleUseCase:
    return PublishScheduleUseCase(
        world.schedules,
        world.config,
        world.staff,
        world.clock,
        world.guard,
        login_emails=world.emails,
        email_sender=world.sender,
        base_url=_BASE_URL,
    )


def _aviso(world: World, *, ligado: bool) -> None:
    world.config.set_settings(
        T1,
        SchedulingSettings(
            calendar=OperationalCalendar.default(),
            validation=ValidationConfig.default(),
            notify_on_publish=ligado,
        ),
    )


def _publicar(world: World, ops: tuple[ScheduleOperation, ...]) -> None:
    gravada = world.schedules.find_by_id(T1, U1, _S1)
    assert gravada is not None
    _publish(world).execute(
        PublishScheduleCommand(world.manager, T1, U1, _S1, gravada.version, ops)
    )


@pytest.fixture
def mundo(world: World) -> World:
    """A escala vazia gravada e a conta de Ana no tenant; o aviso desligado (default)."""
    world.schedules.add(schedule("s1"), blank_change())
    world.emails.add_account("user-ana", _EMAIL_ANA, tenant_id=T1)
    return world


def _publicada(mundo: World) -> World:
    """A base já publicada, com o aviso ligado e a caixa de saída limpa."""
    _publicar(mundo, _BASE)
    _aviso(mundo, ligado=True)
    mundo.sender = RecordingEmailSender()  # a caixa de saída começa depois da base
    return mundo


# --- o critério: ligado envia, desligado não ---------------------------------------------------


def test_desligado_publicar_nao_envia_nem_le_contas(mundo: World) -> None:
    _publicar(mundo, _BASE)
    assert mundo.sender.sent == ()
    assert mundo.emails.calls == []


def test_ligado_publicar_envia_ao_afetado_com_login(mundo: World) -> None:
    _aviso(mundo, ligado=True)
    _publicar(mundo, _BASE)
    (mensagem,) = mundo.sender.sent
    assert mensagem.to == _EMAIL_ANA
    assert mensagem.subject == "Sua escala de 02/11/2026 a 08/11/2026 mudou"
    assert mensagem.body_text == (
        "Olá, Ana.\n"
        "\n"
        "A escala de 02/11/2026 a 08/11/2026 foi publicada com mudanças nos seus turnos.\n"
        "\n"
        "Seus turnos nesta escala:\n"
        "- seg 02/11, 10:00–16:00 · Cozinheiro\n"
        "\n"
        "Veja a sua escala:\n"
        f"{_LINK}\n"
    )
    # Bia também foi afetada, mas não tem login: o diretório só é consultado por Ana.
    assert mundo.emails.calls == [(T1, frozenset({"user-ana"}))]


def test_o_aviso_sai_depois_de_gravar(mundo: World) -> None:
    _aviso(mundo, ligado=True)
    _publicar(mundo, _BASE)
    gravada = mundo.schedules.find_by_id(T1, U1, _S1)
    assert gravada is not None
    assert gravada.version == 1 + len(_BASE)  # uma versão por operação efetiva


# --- quem é afetado ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "ops",
    [
        (RescheduleBand(_F1, at(MONDAY, 11), at(MONDAY, 16)),),
        (RedeclareBandBreak(_F1, 30),),
        (UnassignEmployee(_A_ANA),),
    ],
    ids=["horario-da-faixa", "intervalo-da-faixa", "alocacao-removida"],
)
def test_mudanca_que_ana_ve_a_afeta(mundo: World, ops: tuple[ScheduleOperation, ...]) -> None:
    _publicar(_publicada(mundo), ops)
    assert [m.to for m in mundo.sender.sent] == [_EMAIL_ANA]


def test_alocacao_removida_avisa_que_nao_ha_mais_turnos(mundo: World) -> None:
    _publicar(_publicada(mundo), (UnassignEmployee(_A_ANA),))
    (mensagem,) = mundo.sender.sent
    assert mensagem.body_text.endswith(
        f"Você não tem mais turnos nesta escala.\n\nVeja a sua escala:\n{_LINK}\n"
    )


@pytest.mark.parametrize("base", ["https://app.exemplo.com", "https://app.exemplo.com/"])
def test_link_da_minha_escala_nao_duplica_a_barra(base: str) -> None:
    assert my_schedule_link(base, MONDAY) == _LINK


@pytest.mark.parametrize(
    "ops",
    [
        (ChangeDemandQuantity(_COZ, DemandQuantity(2)),),
        (DeclareWorkloadCounting(_A_ANA, counts=False),),
        (UnassignEmployee(_A_BIA),),
    ],
    ids=["quantidade-da-demanda", "contagem-de-jornada", "so-a-bia-sem-login"],
)
def test_mudanca_que_ana_nao_ve_nao_envia(mundo: World, ops: tuple[ScheduleOperation, ...]) -> None:
    _publicar(_publicada(mundo), ops)
    assert mundo.sender.sent == ()


def test_lote_sem_efeito_nao_grava_nem_envia(mundo: World) -> None:
    _publicar(_publicada(mundo), ())
    assert mundo.sender.sent == ()
    assert mundo.emails.calls == []


def test_conta_de_outro_tenant_nao_recebe(mundo: World) -> None:
    mundo.emails.add_account("user-ana", _EMAIL_ANA, tenant_id=T2)
    _aviso(mundo, ligado=True)
    _publicar(mundo, _BASE)
    assert mundo.sender.sent == ()


def test_registro_desligado_nao_e_destinatario() -> None:
    """Só registros ativos são afetados (doc de domínio §3.8): o desligado não recebe."""
    antes = schedule("s1")
    depois = _aplicar(antes)
    ana = dataclasses.replace(member("ana", active=False), user_id="user-ana")
    visao = StaffView(
        members={_ANA: ana}, function_names={COOK: "Cozinheiro"}, unit_function_ids=frozenset()
    )
    assert affected_employees(antes, depois) == {_ANA}
    assert publication_notices(antes, depois, visao, {"user-ana": _EMAIL_ANA}, _BASE_URL) == ()


def _aplicar(antes: Schedule) -> Schedule:
    return (
        antes.enable_band(_F1, TimeRange(start=at(MONDAY, 10), end=at(MONDAY, 16)))
        .declare_demand(_COZ, _F1, COOK, DemandQuantity(1))
        .assign(_A_ANA, _COZ, _ANA, counts_toward_workload=True, function_exception=False)
    )


# --- a falha do aviso não desfaz a publicação -------------------------------------------------


def test_envio_que_falha_e_absorvido_e_registrado_sem_o_endereco(
    mundo: World, caplog: pytest.LogCaptureFixture
) -> None:
    mundo.sender.start_failing(EmailSenderFailure("smtp fora: ana@example.com"))
    _aviso(mundo, ligado=True)
    with caplog.at_level(logging.ERROR):
        _publicar(mundo, _BASE)
    gravada = mundo.schedules.find_by_id(T1, U1, _S1)
    assert gravada is not None
    assert gravada.version == 1 + len(_BASE)  # uma versão por operação efetiva
    (registro,) = [r for r in caplog.records if "aviso da publicação" in r.getMessage()]
    assert "employee_id=ana" in registro.getMessage()
    assert "EmailSenderFailure" in registro.getMessage()
    assert _EMAIL_ANA not in registro.getMessage()
    assert registro.exc_info is None


def test_leitura_de_contas_que_falha_e_absorvida(
    mundo: World, caplog: pytest.LogCaptureFixture
) -> None:
    mundo.emails.fail_with = RuntimeError("banco fora")
    _aviso(mundo, ligado=True)
    with caplog.at_level(logging.ERROR):
        _publicar(mundo, _BASE)
    assert mundo.sender.sent == ()
    gravada = mundo.schedules.find_by_id(T1, U1, _S1)
    assert gravada is not None
    assert gravada.version == 1 + len(_BASE)  # uma versão por operação efetiva
    assert any("schedule_id=s1" in r.getMessage() for r in caplog.records)


def test_faixa_da_madrugada_mostra_o_dia_civil_do_inicio() -> None:
    """Terça 01h-04h é do dia operacional de segunda (corte 05:00), mas é terça que se chega."""
    terca = MONDAY + timedelta(days=1)
    antes = schedule("s1")
    depois = (
        antes.enable_band(_F1, TimeRange(start=at(terca, 1), end=at(terca, 4)))
        .declare_demand(_COZ, _F1, COOK, DemandQuantity(1))
        .assign(_A_ANA, _COZ, _ANA, counts_toward_workload=True, function_exception=False)
    )
    ana = dataclasses.replace(member("ana"), user_id="user-ana")
    visao = StaffView(
        members={_ANA: ana}, function_names={COOK: "Cozinheiro"}, unit_function_ids=frozenset()
    )
    ((_, mensagem),) = publication_notices(
        antes, depois, visao, {"user-ana": _EMAIL_ANA}, _BASE_URL
    )
    assert "- ter 03/11, 01:00–04:00 · Cozinheiro\n" in mensagem.body_text


def test_falha_ao_montar_o_aviso_tambem_e_absorvida(
    mundo: World, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nada do que roda depois do `save` chega à borda: nem o cálculo dos afetados."""

    def _quebra(*_: object) -> frozenset[EmployeeId]:
        raise RuntimeError("inconsistente")

    monkeypatch.setattr(aviso_module, "affected_employees", _quebra)
    _aviso(mundo, ligado=True)
    with caplog.at_level(logging.ERROR):
        _publicar(mundo, _BASE)
    assert mundo.sender.sent == ()
    assert any("schedule_id=s1" in r.getMessage() for r in caplog.records)
