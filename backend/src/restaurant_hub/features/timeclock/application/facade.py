"""Fachada de leitura de timeclock — o único módulo de timeclock que outro BC pode importar.

O consumidor é o hub (Stage 8.1, ADR 8.1.0001). Sai o previsto contra o realizado, já conciliado,
no que um painel soma: quem, em que dia, em que situação e quantos minutos. Horário de batida,
tolerância e pessoa do relógio ficam de fora.

**A conta é a do `GetAttendanceUseCase`, sem cópia**, e por isso esta fachada recebe o ator, ao
contrário das de staff e de scheduling: o use case autoriza `manage_attendance` na unidade, além do
que o consumidor já autorizou. O ator é opaco aqui, e as exceções sobem sem tradução.

Staff pergunta outra coisa, pela `ClockLinkUsageFacade`: se o registro está ligado a uma pessoa do
relógio, antes de apagá-lo (issue #194, ADR 0.0.0043). Essa não autoriza: quem consome já o fez.
"""

from dataclasses import dataclass
from datetime import date, datetime

from restaurant_hub.features.timeclock.application.dtos.queries import GetAttendanceQuery
from restaurant_hub.features.timeclock.application.ports.out.clock_person_link_repository import (
    ClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.application.use_cases.get_attendance import (
    GetAttendanceUseCase,
)
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import TenantId, UnitId


@dataclass(frozen=True)
class AttendanceEntry:
    """Um turno previsto, ou o trabalho fora de escala de um dia.

    Attributes:
        employee_id: o registro, sempre ativo.
        operational_day: o dia.
        status: a situação (`attendance.md` §5.1), pelo valor.
        planned_minutes: o previsto; `None` no trabalho fora de escala.
        worked_minutes: zero na falta, `None` quando desconhecido.
    """

    employee_id: str
    operational_day: date
    status: str
    planned_minutes: int | None
    worked_minutes: int | None


@dataclass(frozen=True)
class AttendancePeriod:
    """O ponto da unidade num período.

    Attributes:
        entries: por dia, início e nome.
        has_clock: a unidade tem relógio configurado.
        covered_until: até quando as marcações chegaram; `None` = não se sabe, e nada é falta.
        last_synced_at: a leitura mais recente entre os relógios; `None` se nenhum foi lido.
    """

    entries: tuple[AttendanceEntry, ...]
    has_clock: bool
    covered_until: datetime | None
    last_synced_at: datetime | None


class AttendanceReadFacade:
    """O previsto contra o realizado, para outro BC."""

    def __init__(self, get_attendance: GetAttendanceUseCase) -> None:
        self._get_attendance = get_attendance

    def read_period(
        self, actor: object, tenant_id: str, unit_id: str, first_day: date, last_day: date
    ) -> AttendancePeriod:
        """De `first_day` a `last_day`, inclusive.

        Raises:
            Exception: as do use case, sem tradução: a recusa de acesso, o período inválido e o
                fuso da unidade que não se pôde ler.
        """
        result = self._get_attendance.execute(
            GetAttendanceQuery(
                actor=actor,
                tenant_id=TenantId(tenant_id),
                unit_id=UnitId(unit_id),
                first_day=first_day,
                last_day=last_day,
            )
        )
        synced = [s.last_synced_at for s in result.sources if s.last_synced_at is not None]
        return AttendancePeriod(
            entries=tuple(
                AttendanceEntry(
                    employee_id=row.employee_id,
                    operational_day=row.operational_day,
                    status=row.status,
                    planned_minutes=None if row.planned is None else row.planned.planned_minutes,
                    worked_minutes=row.worked_minutes,
                )
                for row in result.rows
            ),
            has_clock=bool(result.sources),
            covered_until=result.covered_until,
            last_synced_at=max(synced, default=None),
        )


class ClockLinkUsageFacade:
    """Se o ponto ainda cita um registro, para quem quer apagá-lo.

    O vínculo é o único caminho entre os dois: a marcação guarda só a pessoa do relógio.
    """

    def __init__(self, links: ClockPersonLinkRepository) -> None:
        self._links = links

    def is_employee_linked(self, tenant_id: str, unit_id: str, employee_id: str) -> bool:
        """Se o registro está ligado a uma pessoa do relógio na unidade."""
        links = self._links.list_links(TenantId(tenant_id), UnitId(unit_id))
        return any(link.employee_id == employee_id for link in links)
