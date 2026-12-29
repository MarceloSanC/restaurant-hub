"""Port de saída: os vínculos entre a pessoa do relógio e o registro da unidade (Stage 7.4).

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-LR1 — um para um na unidade.** Uma referência tem no máximo um registro, e um registro,
  no máximo uma referência. Vale também entre gravações simultâneas.
- **L-LR2 — repetir não é erro.** Gravar de novo o mesmo par não muda nada.
- **L-LR3 — endereço.** Outra unidade e outro restaurante não interferem: a mesma pessoa pode
  ter um vínculo em cada unidade.
- **L-LR4 — remover** diz se havia o que remover, e não toca em marcação.
"""

from typing import Protocol

from restaurant_hub.features.timeclock.domain.entities.clock_person_link import ClockPersonLink
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    EmployeeId,
    TenantId,
    UnitId,
)


class ClockPersonLinkRepository(Protocol):
    """Persistência dos vínculos."""

    def list_links(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[ClockPersonLink, ...]:
        """Os vínculos da unidade, sem ordem garantida (L-LR3)."""
        ...

    def add(self, link: ClockPersonLink) -> None:
        """Grava o vínculo (L-LR1, L-LR2).

        Raises:
            ClockPersonAlreadyLinkedError: a pessoa já tem outro registro na unidade.
            EmployeeAlreadyLinkedError: o registro já tem outra pessoa.
        """
        ...

    def remove(self, tenant_id: TenantId, unit_id: UnitId, employee_id: EmployeeId) -> bool:
        """Apaga o vínculo do registro; `False` se não existia (L-LR4)."""
        ...
