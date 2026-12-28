"""Use case: a prévia do auto-preenchimento — propõe, sem gravar nem avisar (ADR 5.2.0001).

Lê o que o avaliador lê (configuração, vizinhas e quadro, pelos mesmos ajudantes do
publicar), mais a preferência de turno e as últimas escalas da unidade, base do rodízio, e
pede a proposta à estratégia de domínio (ADR 5.1.0001).

**Não há use case de aplicar.** A proposta sai como operações `AssignEmployee`, com os ids
já gerados: o cliente as publica por `publish_schedule`, sobre a versão que viu — uma escrita
só, com a trava de versão, a avaliação e a trilha dela (ADR 4.1.0001; ADR 4.3.0001).
"""

from restaurant_hub.features.scheduling.application.dtos.commands import AssignEmployee
from restaurant_hub.features.scheduling.application.dtos.queries import PreviewAutofillQuery
from restaurant_hub.features.scheduling.application.dtos.results import (
    AutofillPreviewResult,
    to_autofill_preview_result,
)
from restaurant_hub.features.scheduling.application.ports.out.access_guard import (
    PERMISSION_MANAGE_SCHEDULE,
    AccessGuard,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_config_repository import (
    ScheduleConfigRepository,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_repository import (
    ScheduleRepository,
)
from restaurant_hub.features.scheduling.application.ports.out.staff_read_port import (
    StaffReadPort,
)
from restaurant_hub.features.scheduling.application.use_cases._inputs import (
    facts_of,
    load_staff,
    neighbours_of,
    settings_of,
)
from restaurant_hub.features.scheduling.application.use_cases._publish import (
    apply_operations,
    load_for_edit,
)
from restaurant_hub.features.scheduling.domain.services.autofill.autofill_request import (
    AutofillRequest,
    DeclaredPreference,
)
from restaurant_hub.features.scheduling.domain.services.autofill.autofill_strategy_protocol import (
    AutofillStrategy,
)
from restaurant_hub.features.scheduling.domain.services.autofill.fairness_score import (
    HISTORY_WEEKS,
)
from restaurant_hub.features.scheduling.domain.services.validation.context import (
    EvaluationContext,
)
from restaurant_hub.features.scheduling.domain.value_objects.day_part import DayPartMap
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import AssignmentId
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class PreviewAutofillUseCase:
    """Propõe as alocações que completam a escala gravada."""

    def __init__(  # noqa: PLR0913 — três leituras, ids, a estratégia de domínio e o guard
        self,
        schedules: ScheduleRepository,
        config: ScheduleConfigRepository,
        staff: StaffReadPort,
        ids: IdGenerator,
        strategy: AutofillStrategy,
        guard: AccessGuard,
    ) -> None:
        self._schedules = schedules
        self._config = config
        self._staff = staff
        self._ids = ids
        self._strategy = strategy
        self._guard = guard

    def execute(self, query: PreviewAutofillQuery) -> AutofillPreviewResult:
        """As operações propostas, as vagas que seguem abertas e a carga de cada registro.

        Raises:
            ScheduleNotFoundError: escala inexistente no endereço (tenant, unidade, escala).
            ScheduleVersionConflictError: a escala mudou desde a versão que o editor viu.
            MissingStaffRecordsError: registro alocado que staff não devolve.
        """
        # (0) Autorização do alvo do command antes de tudo (ADR 4.3.0002 §3).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_SCHEDULE,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        loaded = load_for_edit(
            self._schedules,
            (query.tenant_id, query.unit_id, query.schedule_id),
            query.expected_version,
        )
        settings = settings_of(self._config, query.tenant_id)
        previous, following = neighbours_of(self._schedules, loaded)
        view = load_staff(
            self._staff,
            query.tenant_id,
            query.unit_id,
            tuple(e for e in (loaded, previous, following) if e is not None),
            with_roster=True,
            with_unit_functions=False,
        )
        facts = facts_of(view)
        # Uma leitura só. O período é semanal: a janela do rodízio cabe em `HISTORY_WEEKS`
        # escalas, e a estratégia descarta a que cair fora dela.
        history = self._schedules.list_ending_before(
            query.tenant_id, query.unit_id, loaded.period.first_day, HISTORY_WEEKS
        )
        proposal = self._strategy.propose(
            AutofillRequest(
                context=EvaluationContext(
                    schedule=loaded, facts=facts, previous=previous, next=following
                ),
                config=settings.validation,
                preferences=tuple(
                    DeclaredPreference(member.employee_id, member.shift_preference)
                    for member in view.members.values()
                    if member.active
                ),
                history=history,
                day_parts=DayPartMap.default(),
            )
        )
        operations = tuple(
            AssignEmployee(
                assignment_id=AssignmentId(str(self._ids.next_id())),
                demand_id=allocation.demand_id,
                employee_id=allocation.employee_id,
            )
            for allocation in proposal.allocations
        )
        filled = apply_operations(loaded, operations, view).schedule
        return to_autofill_preview_result(
            operations,
            proposal.uncovered,
            EvaluationContext(schedule=filled, facts=facts),
            view.members,
        )
