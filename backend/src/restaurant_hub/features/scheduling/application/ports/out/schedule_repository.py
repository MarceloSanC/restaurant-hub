"""Port de saída: persistência da escala e da trilha de mudanças (ADR 4.3.0004).

**Uma escrita carrega a mudança.** `add` e `save` recebem a `ScheduleChange` — quem,
quando, versão anterior, operações efetivas e violações aceitas — e o adapter (Stage 4.4,
ADRs 4.4.0002 e 4.4.0003) grava estado e trilha **na mesma transação**. Cada use case
escreve uma vez, então a regra 10 do `check_layout` (ADR 2.6.0002 §5) não exige unidade de
trabalho.

`ScheduleChange` **não define método algum**: a regra 10 classifica como escrita todo
método não-leitura de classe declarada em `*_repository.py`.

**Leis** (suíte `tests/contract/features/scheduling/test_schedule_repository_laws.py`):

- **L-SC1 — `add` é inserção.** Id de escala já gravado, em qualquer tenant ⇒
  `IdentifierInUseError`. Ordem do `add`: id da escala → período (L-SC2) → ids internos
  (L-SC4).
- **L-SC2 — dias disjuntos.** `add` cujo período cruza dia de outra escala do mesmo
  (tenant, unidade) ⇒ `SchedulePeriodTakenError` (invariante 4 da 4.1). Atômica no
  adapter; limite de concorrência declarado (ADR 3.2.0001).
- **L-SC3 — estado e trilha juntos.** A mudança é gravada com o estado, ou nenhum dos dois.
- **L-SC4 — `save` otimista; ids internos únicos na unidade.** Inexistente no endereço ⇒
  `ScheduleNotFoundError`; versão gravada ≠ `expected_version` ⇒
  `ScheduleVersionConflictError` (com a atual); id interno já usado por **outra** escala do
  mesmo (tenant, unidade) ⇒ `IdentifierInUseError`, **no `save` e no `add`**. Ordem do
  `save`: endereço → versão → vizinhas (L-SC9) → ids. O erro relata o primeiro tipo em
  conflito na ordem faixa → demanda → alocação e, dele, o **menor id por codepoint** entre
  todas as outras escalas da unidade — forma que não depende de ordem de gravação, que um
  banco não tem.
- **L-SC5 — endereço de três partes.** Outro tenant ou unidade ⇒ `None`, e nunca aparece
  em listagem.
- **L-SC6 — recorte.** `list_in_range` = as escalas que cruzam [first_day, last_day],
  ordenadas por first_day.
- **L-SC7 — anteriores.** `list_ending_before` = last_day < before, da mais recente, no
  máximo `limit`.
- **L-SC8 — fidelidade.** O lido é o gravado, campo a campo, inclusive a versão e a ordem
  das tuplas de faixas, demandas e alocações — depois de `add` e depois de `save`.
- **L-SC9 — `save` confere as vizinhas lidas** (issue #199, ADR 4.4.0005). A avaliação do
  use case lê a anterior e a seguinte adjacentes (ADR 4.2.0002 §1) **antes** da escrita;
  `save` recebe o que ela leu (`ExpectedNeighbours`) e, com a mesma atomicidade da versão,
  compara cada vaga — a escala da unidade que termina no dia anterior ao período e a que
  começa no dia seguinte — com o esperado: outra escala, outra versão, vaga que esvaziou
  **ou vaga vazia que passou a ter escala** ⇒ `ScheduleVersionConflictError` com
  `changed_neighbour_id` (a escala que ocupa a vaga, ou a esperada se a vaga esvaziou) e as
  versões da editada. A anterior é conferida antes da seguinte. Fecha o write skew de
  fronteira: duas publicações em semanas adjacentes, cada uma avaliada contra o estado
  antigo da outra, não comitam as duas.
- **L-SC10 — recorte por dia** (issue #453). `list_days` = as escalas de `list_in_range`, na
  mesma ordem, cada uma só com as faixas cujo **dia operacional** está em
  [first_day, last_day], na ordem e com o conteúdo de L-SC8. A escala sem faixa no recorte
  vem com a tupla vazia: o dia dela tem escala.
- **L-SC11 — uso do registro** (issue #194). `exists_by_employee` = alguma alocação da unidade,
  em escala de **qualquer** data, é do registro. Conta o estado gravado; o que só a trilha cita
  (alocação já retirada) não conta.
- **L-SC12 — uso da função** (issue #194). `exists_by_job_function` = alguma demanda do
  restaurante, em **qualquer** unidade e data, pede a função, ainda que com quantidade zero.

**Período e calendário são da criação** (Stage 4.4). Nenhuma mutação do domínio os muda — o
calendário é fotografado (ADR 4.1.0009). `save` grava as faixas e a versão; uma escala que
chegue a ele com período ou calendário diferentes dos gravados está **fora do contrato**, e
por isso `save` não tem como violar L-SC2.
"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

from restaurant_hub.features.scheduling.application.dtos.commands import ScheduleOperation
from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.entities.shift_band import ShiftBand
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    EmployeeId,
    JobFunctionId,
    ScheduleId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.scheduling.domain.value_objects.operational_calendar import (
    OperationalCalendar,
)
from restaurant_hub.features.scheduling.domain.value_objects.schedule_period import (
    SchedulePeriod,
)
from restaurant_hub.features.scheduling.domain.value_objects.violation import Violation


@dataclass(frozen=True)
class NeighbourVersion:
    """Uma vizinha como a avaliação a leu: qual escala e em que versão (L-SC9)."""

    schedule_id: ScheduleId
    version: int


@dataclass(frozen=True)
class ExpectedNeighbours:
    """As duas vagas adjacentes como a avaliação as leu; `None` = vaga vazia (L-SC9).

    Sem método, como `ScheduleChange` (regra 10 do `check_layout`).

    Attributes:
        previous: a escala da unidade que termina no dia anterior ao período.
        following: a que começa no dia seguinte ao período.
    """

    previous: NeighbourVersion | None
    following: NeighbourVersion | None


@dataclass(frozen=True)
class ScheduleChange:
    """O registro de uma mudança — a entrada da trilha de auditoria (4.4).

    Attributes:
        author_user_id: quem — o `user_id` do escopo autorizado.
        occurred_at: quando — `Clock.now()`: instante absoluto, **aware**. Valor ingênuo
            está fora do contrato (Stage 4.4).
        previous_version: a versão sobre a qual a mudança foi feita; `None` na criação.
        operations: o quê — as operações **efetivas**, em ordem (no-ops fora).
        acknowledged: as violações `warn` introduzidas e aceitas conscientemente.
    """

    author_user_id: str
    occurred_at: datetime
    previous_version: int | None
    operations: tuple[ScheduleOperation, ...]
    acknowledged: tuple[Violation, ...]


@dataclass(frozen=True)
class ScheduledDays:
    """O recorte de uma escala por dias operacionais, só para leitura (L-SC10).

    Não é o agregado: faltam as faixas dos outros dias. Quem edita ou valida lê a `Schedule`.

    Attributes:
        period: o período da escala inteira.
        calendar: o calendário fotografado nela.
        bands: as faixas dos dias pedidos.
    """

    period: SchedulePeriod
    calendar: OperationalCalendar
    bands: tuple[ShiftBand, ...]


def only_days(schedule: ScheduledDays, first_day: date, last_day: date) -> ScheduledDays:
    """Só as faixas de `first_day` a `last_day`. Quem diz o dia é o calendário da escala."""
    return ScheduledDays(
        period=schedule.period,
        calendar=schedule.calendar,
        bands=tuple(
            band
            for band in schedule.bands
            if first_day <= schedule.calendar.operational_day_of(band.time_range.start) <= last_day
        ),
    )


class ScheduleRepository(Protocol):
    """Escalas por (tenant, unidade), com a trilha de cada escrita."""

    def add(self, schedule: Schedule, change: ScheduleChange) -> None:
        """Insere a escala nova com a sua mudança de criação (L-SC1, L-SC2, L-SC3)."""
        ...

    def save(
        self,
        schedule: Schedule,
        expected_version: int,
        expected_neighbours: ExpectedNeighbours,
        change: ScheduleChange,
    ) -> None:
        """Substitui a escala se ela e as vizinhas estão como lidas (L-SC3, L-SC4, L-SC9).

        `expected_neighbours` é obrigatório: um escritor que não declarasse o que leu
        reabriria o write skew sem que nada o recusasse.
        """
        ...

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, schedule_id: ScheduleId
    ) -> Schedule | None:
        """A escala no endereço de três partes, ou `None` (L-SC5)."""
        ...

    def list_in_range(
        self, tenant_id: TenantId, unit_id: UnitId, first_day: date, last_day: date
    ) -> tuple[Schedule, ...]:
        """As escalas da unidade que cruzam o recorte, por first_day (L-SC6)."""
        ...

    def list_days(
        self, tenant_id: TenantId, unit_id: UnitId, first_day: date, last_day: date
    ) -> tuple[ScheduledDays, ...]:
        """As faixas dos dias do recorte, por escala, sem ler o resto dela (L-SC10)."""
        ...

    def list_ending_before(
        self, tenant_id: TenantId, unit_id: UnitId, before: date, limit: int
    ) -> tuple[Schedule, ...]:
        """As escalas que terminam antes de `before`, mais recente primeiro (L-SC7)."""
        ...

    def exists_by_employee(
        self, tenant_id: TenantId, unit_id: UnitId, employee_id: EmployeeId
    ) -> bool:
        """Se alguma escala da unidade aloca o registro (L-SC11)."""
        ...

    def exists_by_job_function(self, tenant_id: TenantId, job_function_id: JobFunctionId) -> bool:
        """Se alguma escala do restaurante pede a função (L-SC12)."""
        ...
