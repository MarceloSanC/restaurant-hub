"""A configuração de escala do restaurante: ler, gravar e valer dali para frente (Stage 4.8).

ADR 4.8.0001. Os dois use cases sobre os fakes, e o critério de aceite da issue #285 pelos
use cases de escala: a escala criada depois nasce no calendário gravado, a já gravada guarda
o seu, a avaliação seguinte usa a validação gravada, e a violação que só existe porque a
validação mudou não recusa nem pede aceite numa publicação que não a introduziu.
"""

import dataclasses
from datetime import time, timedelta

import pytest

from restaurant_hub.features.scheduling.application.dtos.commands import (
    AssignEmployee,
    CreateScheduleCommand,
    DeclareDemand,
    EnableBand,
    PublishScheduleCommand,
    ScheduleOperation,
    UpdateSchedulingSettingsCommand,
)
from restaurant_hub.features.scheduling.application.dtos.queries import (
    GetScheduleQuery,
    GetSchedulingSettingsQuery,
)
from restaurant_hub.features.scheduling.application.dtos.results import SchedulingSettingsResult
from restaurant_hub.features.scheduling.application.errors import (
    BlockingViolationsError,
    InvalidScheduleRequestError,
    SchedulePeriodTakenError,
    SchedulingSettingsVersionConflictError,
)
from restaurant_hub.features.scheduling.application.use_cases.create_schedule import (
    CreateScheduleUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.get_schedule import (
    GetScheduleUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.get_scheduling_settings import (
    GetSchedulingSettingsUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.publish_schedule import (
    PublishScheduleUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.update_scheduling_settings import (
    UpdateSchedulingSettingsUseCase,
)
from restaurant_hub.features.scheduling.domain.exceptions.errors import (
    InvalidSchedulePeriodError,
)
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
    DayCutoff,
    OperationalCalendar,
    Weekday,
)
from restaurant_hub.features.scheduling.domain.value_objects.time_range import TimeRange
from restaurant_hub.features.scheduling.domain.value_objects.validation_config import (
    EnforcementMode,
    PolicyKind,
    PolicyRule,
    ValidationConfig,
)
from tests.unit.features.scheduling.application.conftest import (
    COOK,
    MONDAY,
    T1,
    T2,
    U1,
    World,
    at,
    blank_change,
    member,
    schedule,
)

pytestmark = pytest.mark.unit

_QUARTA = OperationalCalendar(week_start=Weekday.WEDNESDAY, day_cutoff=DayCutoff(time(5)))
# Teto diário de 5h, em block: a faixa de 6h de Ana (seg 10-16) passa a violar.
_TETO_CURTO = dataclasses.replace(
    ValidationConfig.default(),
    daily_cap=PolicyRule(enabled=True, mode=EnforcementMode.BLOCK),
    daily_cap_minutes=300,
)


def _get(world: World) -> GetSchedulingSettingsUseCase:
    return GetSchedulingSettingsUseCase(world.config, world.guard)


def _update(world: World) -> UpdateSchedulingSettingsUseCase:
    return UpdateSchedulingSettingsUseCase(world.config, world.guard)


def _gravar(
    world: World,
    *,
    calendar: OperationalCalendar | None = None,
    validation: ValidationConfig | None = None,
    expected_version: object = 0,
    notify_on_publish: bool = False,
) -> SchedulingSettingsResult:
    return _update(world).execute(
        UpdateSchedulingSettingsCommand(
            world.manager,
            T1,
            calendar or OperationalCalendar.default(),
            validation or ValidationConfig.default(),
            expected_version,  # type: ignore[arg-type]
            notify_on_publish,
        )
    )


# --- ler e gravar ----------------------------------------------------------------------------


def test_tenant_que_nunca_gravou_le_os_defaults_na_versao_0(world: World) -> None:
    lida = _get(world).execute(GetSchedulingSettingsQuery(world.manager, T1))
    assert lida == SchedulingSettingsResult(
        calendar=OperationalCalendar.default(),
        validation=ValidationConfig.default(),
        notify_on_publish=False,
        version=0,
    )


def test_gravar_devolve_a_versao_nova_e_a_leitura_a_ve(world: World) -> None:
    gravada = _gravar(world, calendar=_QUARTA, validation=_TETO_CURTO, notify_on_publish=True)
    assert gravada == SchedulingSettingsResult(_QUARTA, _TETO_CURTO, True, 1)
    assert _get(world).execute(GetSchedulingSettingsQuery(world.manager, T1)) == gravada
    # A gravação é inteira: a segunda, sem o aviso, o desliga (Stage 4.6).
    segunda = _gravar(world, expected_version=1)
    assert segunda.version == 2  # noqa: PLR2004
    assert segunda.calendar == OperationalCalendar.default()
    assert segunda.notify_on_publish is False


def test_versao_vencida_e_recusada_e_nada_muda(world: World) -> None:
    _gravar(world, calendar=_QUARTA)
    with pytest.raises(SchedulingSettingsVersionConflictError) as excinfo:
        _gravar(world, validation=_TETO_CURTO, expected_version=0)
    assert (excinfo.value.expected_version, excinfo.value.current_version) == (0, 1)
    lida = _get(world).execute(GetSchedulingSettingsQuery(world.manager, T1))
    assert (lida.calendar, lida.validation, lida.version) == (
        _QUARTA,
        ValidationConfig.default(),
        1,
    )


@pytest.mark.parametrize("versao", [-1, True, "1", 1.0], ids=["negativa", "bool", "texto", "float"])
def test_versao_esperada_que_nao_e_inteiro_nao_negativo_e_pedido_invalido(
    world: World, versao: object
) -> None:
    with pytest.raises(InvalidScheduleRequestError):
        _gravar(world, expected_version=versao)
    assert "save_settings" not in world.config.calls


def test_a_gravacao_de_um_tenant_nao_toca_a_do_outro(world: World) -> None:
    _gravar(world, calendar=_QUARTA)
    assert world.config.find_settings(T2) is None


# --- critério de aceite: vale dali para frente ----------------------------------------------


def _create(world: World) -> CreateScheduleUseCase:
    return CreateScheduleUseCase(world.schedules, world.config, world.ids, world.clock, world.guard)


def _criar(world: World, first_day: object) -> ScheduleId:
    resumo = _create(world).execute(
        CreateScheduleCommand(world.manager, T1, U1, first_day)  # type: ignore[arg-type]
    )
    return resumo.schedule_id


def test_escala_criada_depois_nasce_no_calendario_gravado_e_a_antiga_guarda_o_seu(
    world: World,
) -> None:
    world.schedules.add(dataclasses.replace(schedule("s1"), version=1), blank_change())
    _gravar(world, calendar=_QUARTA)

    quarta_seguinte = MONDAY + timedelta(days=9)
    nova = world.schedules.find_by_id(T1, U1, _criar(world, quarta_seguinte))
    antiga = world.schedules.find_by_id(T1, U1, ScheduleId("s1"))
    assert nova is not None
    assert antiga is not None
    assert nova.calendar == _QUARTA
    assert antiga.calendar == OperationalCalendar.default()
    assert (antiga.period.first_day, antiga.period.last_day) == (
        MONDAY,
        MONDAY + timedelta(days=6),
    )


def test_a_transicao_e_declarada_os_dias_entre_os_calendarios_nao_tem_escala(
    world: World,
) -> None:
    """ADR 4.8.0001 §6: a segunda 09/11 desalinhou, a quarta 04/11 cruza a escala antiga."""
    world.schedules.add(dataclasses.replace(schedule("s1"), version=1), blank_change())
    _gravar(world, calendar=_QUARTA)
    with pytest.raises(InvalidSchedulePeriodError):
        _criar(world, MONDAY + timedelta(days=7))
    with pytest.raises(SchedulePeriodTakenError):
        _criar(world, MONDAY + timedelta(days=2))


_F1, _D1 = ShiftBandId("f1"), ShiftDemandId("d1")


def _semear_ana_de_seis_horas(world: World) -> None:
    world.staff.add_member(T1, member("carla"))
    escala = (
        schedule("s1")
        .enable_band(_F1, TimeRange(start=at(MONDAY, 10), end=at(MONDAY, 16)))
        .declare_demand(_D1, _F1, COOK, DemandQuantity(1))
        .assign(AssignmentId("a-ana"), _D1, EmployeeId("ana"))
    )
    world.schedules.add(dataclasses.replace(escala, version=1), blank_change())


def _publicar(world: World) -> PublishScheduleUseCase:
    return PublishScheduleUseCase(
        world.schedules,
        world.config,
        world.staff,
        world.clock,
        world.guard,
        login_emails=world.emails,
        email_sender=world.sender,
        base_url="https://app.exemplo.com",
    )


def _faixa_de_terca(horas_ate: int, quem: str | None) -> tuple[ScheduleOperation, ...]:
    terca = MONDAY + timedelta(days=1)
    ops: list[ScheduleOperation] = [
        EnableBand(ShiftBandId("f2"), TimeRange(start=at(terca, 10), end=at(terca, horas_ate))),
        DeclareDemand(ShiftDemandId("d2"), ShiftBandId("f2"), COOK, DemandQuantity(1)),
    ]
    if quem is not None:
        ops.append(AssignEmployee(AssignmentId(f"a-{quem}"), ShiftDemandId("d2"), EmployeeId(quem)))
    return tuple(ops)


def test_a_avaliacao_seguinte_usa_a_validacao_gravada(world: World) -> None:
    _semear_ana_de_seis_horas(world)
    lida = GetScheduleUseCase(world.schedules, world.config, world.staff, world.guard)
    consulta = GetScheduleQuery(world.manager, T1, U1, ScheduleId("s1"))
    assert lida.execute(consulta).violations == ()

    _gravar(world, validation=_TETO_CURTO)

    (violacao,) = lida.execute(consulta).violations
    assert (violacao.policy, violacao.mode) == (PolicyKind.DAILY_CAP, EnforcementMode.BLOCK)


def test_violacao_que_so_existe_pela_validacao_nova_nao_recusa_quem_nao_a_introduziu(
    world: World,
) -> None:
    _semear_ana_de_seis_horas(world)
    _gravar(world, validation=_TETO_CURTO)
    publicacao = _publicar(world)
    publicada = publicacao.execute(
        PublishScheduleCommand(
            world.manager, T1, U1, ScheduleId("s1"), 1, _faixa_de_terca(12, None)
        )
    )
    assert publicada.summary.version == 3  # noqa: PLR2004
    assert [(v.policy, v.mode) for v in publicada.violations] == [
        (PolicyKind.DAILY_CAP, EnforcementMode.BLOCK)
    ]


def test_a_mesma_regra_recusa_a_violacao_que_o_lote_introduz(world: World) -> None:
    _semear_ana_de_seis_horas(world)
    _gravar(world, validation=_TETO_CURTO)
    with pytest.raises(BlockingViolationsError) as excinfo:
        _publicar(world).execute(
            PublishScheduleCommand(
                world.manager, T1, U1, ScheduleId("s1"), 1, _faixa_de_terca(16, "carla")
            )
        )
    (introduzida,) = excinfo.value.violations
    assert introduzida.policy is PolicyKind.DAILY_CAP
    assert introduzida.employee_id == EmployeeId("carla")
