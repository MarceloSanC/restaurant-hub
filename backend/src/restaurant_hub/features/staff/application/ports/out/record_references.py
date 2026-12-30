"""Ports de saída: se outro módulo ainda cita um registro de staff (issue #194, ADR 0.0.0043).

A consulta reversa do ADR 4.1.0006 §3. Escala e ponto guardam o id do funcionário e o da função
como texto, sem chave estrangeira (ADR 3.3.0002): quem apaga pergunta antes. Staff não sabe quem
responde: cada módulo que guarda o id entra por um adapter próprio.

São dois ports porque nem todo módulo guarda os dois ids: o ponto só conhece o funcionário.

**As leis** (suítes `test_employee_references_laws.py` e `test_job_function_references_laws.py`):

- **L-REF1 — citou, conta.** Vale para o passado e para o futuro, sem prazo.
- **L-REF2 — endereço do registro.** Só conta a citação do mesmo (restaurante, unidade,
  registro).
- **L-REF3 — a função é do restaurante.** Conta a citação em qualquer unidade dele, e nenhuma de
  outro restaurante.
- **L-REF4 — não autoriza e não diz onde.** A resposta é sim ou não: quem apaga pode não alcançar a
  unidade em que a função está em uso.

A resposta vale para o instante da leitura. Entre ela e a remoção há uma janela, declarada no
ADR 0.0.0043.
"""

from typing import Protocol

from restaurant_hub.features.staff.domain.value_objects.identifiers import (
    EmployeeId,
    JobFunctionId,
    TenantId,
    UnitId,
)


class EmployeeReferences(Protocol):
    """Quem pode citar um registro de funcionário."""

    def is_employee_referenced(
        self, tenant_id: TenantId, unit_id: UnitId, employee_id: EmployeeId
    ) -> bool:
        """Se o registro é citado (L-REF1, L-REF2)."""
        ...


class JobFunctionReferences(Protocol):
    """Quem pode citar uma função de trabalho, fora o próprio cadastro."""

    def is_job_function_referenced(
        self, tenant_id: TenantId, job_function_id: JobFunctionId
    ) -> bool:
        """Se a função é citada em alguma unidade do restaurante (L-REF1, L-REF3)."""
        ...
