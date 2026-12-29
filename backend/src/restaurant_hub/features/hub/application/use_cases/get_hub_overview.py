"""Use case: os painéis do hub, de uma unidade ou da Unidade Geral (Stages 8.1 e 8.2).

Lê de cada unidade a escala, a equipe e o ponto, e entrega a conta ao domínio. Uma unidade por
vez: cada uma conta os dias no próprio fuso e tem a própria cobertura, e a Unidade Geral é o
conjunto delas, nunca uma média. Nada é gravado (ADR 8.1.0001).
"""

from restaurant_hub.features.hub.application.dtos.queries import GetHubOverviewQuery
from restaurant_hub.features.hub.application.dtos.results import (
    HubOverviewResult,
    UnitOverviewResult,
)
from restaurant_hub.features.hub.application.ports.out.access_guard import (
    PERMISSION_VIEW_HUB,
    AccessGuard,
    Actor,
)
from restaurant_hub.features.hub.application.ports.out.attendance_read_port import (
    AttendanceReadPort,
)
from restaurant_hub.features.hub.application.ports.out.schedule_read_port import ScheduleReadPort
from restaurant_hub.features.hub.application.ports.out.staff_read_port import StaffReadPort
from restaurant_hub.features.hub.application.ports.out.unit_directory import UnitDirectory
from restaurant_hub.features.hub.domain.services.unit_panel import build_unit_panel
from restaurant_hub.features.hub.domain.value_objects.facts import UnitRef
from restaurant_hub.features.hub.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.hub.domain.value_objects.period import HubPeriod


class GetHubOverviewUseCase:
    """Os painéis das unidades autorizadas, calculados na hora."""

    def __init__(
        self,
        schedule: ScheduleReadPort,
        staff: StaffReadPort,
        attendance: AttendanceReadPort,
        units: UnitDirectory,
        guard: AccessGuard,
    ) -> None:
        self._schedule = schedule
        self._staff = staff
        self._attendance = attendance
        self._units = units
        self._guard = guard

    def execute(self, query: GetHubOverviewQuery) -> HubOverviewResult:
        """Um painel por unidade.

        Raises:
            InvalidHubPeriodError: período invertido, longo demais ou fora dos anos aceitos.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        tenant_id, units = self._authorized_units(query)
        period = HubPeriod(query.first_day, query.last_day)
        return HubOverviewResult(
            first_day=period.first_day,
            last_day=period.last_day,
            units=tuple(self._overview(query.actor, tenant_id, unit, period) for unit in units),
        )

    def _authorized_units(self, query: GetHubOverviewQuery) -> tuple[TenantId, tuple[UnitRef, ...]]:
        """A unidade pedida, ou todas as que o ator enxerga, **cada uma autorizada**.

        Uma negada nega o pedido: tirá-la da conta em silêncio faria a soma de parte passar pela
        soma de tudo. Sem unidade nenhuma a pergunta vai sem unidade, e só o dono passa.
        """
        if query.unit_id is not None:
            scope = self._guard.authorize(query.actor, PERMISSION_VIEW_HUB, unit_id=query.unit_id)
            visible = self._units.visible_units(query.actor)
            return scope.tenant_id, tuple(u for u in visible if u.unit_id == query.unit_id)
        visible = self._units.visible_units(query.actor)
        targets: list[UnitId | None] = [unit.unit_id for unit in visible]
        scopes = [
            self._guard.authorize(query.actor, PERMISSION_VIEW_HUB, unit_id=target)
            for target in targets or [None]
        ]
        return scopes[0].tenant_id, visible

    def _overview(
        self, actor: Actor, tenant_id: TenantId, unit: UnitRef, period: HubPeriod
    ) -> UnitOverviewResult:
        first, last = period.first_day, period.last_day
        with self._schedule.single_reading():
            # O ponto primeiro: ele lê a escala com um dia a mais de cada lado, e o período do hub
            # sai dessa leitura. Na ordem inversa seriam duas.
            attendance = self._attendance.read_attendance(
                actor, tenant_id, unit.unit_id, first, last
            )
            staffing = self._schedule.read_staffing(tenant_id, unit.unit_id, first, last)
        team = self._staff.list_team(tenant_id, unit.unit_id)
        return UnitOverviewResult(
            unit=unit,
            has_clock=attendance.has_clock,
            covered_until=attendance.covered_until,
            last_synced_at=attendance.last_synced_at,
            panel=build_unit_panel(period, staffing, team, attendance.facts),
        )
