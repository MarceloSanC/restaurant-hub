"""Use case: remover definitivamente o registro de um funcionário.

É o irmão duro de `deactivate_employee`, e existe para o **cadastro criado por
engano** (ADR 3.2.0006): aqui a história some. Quem saiu da equipe é
**desligado**, não apagado.

**Registro citado pela escala ou pelo ponto não se apaga — desliga-se** (lei L-E5,
issue #194, ADR 0.0.0043). Sem ele, a escala que o aloca recusa leitura e edição
(ADR 4.3.0003 §3). O id mora em outro módulo, sem chave estrangeira, então a
guarda é daqui, pelo port `EmployeeReferences`: uma pergunta a cada módulo que
guarda o id. É a última checagem antes da remoção, o que deixa a menor janela
possível para uma alocação concorrente; o que sobra dela está declarado no ADR.

**Registro com login não se apaga — desliga-se primeiro** (Stage 3.5, ADR
3.5.0003 §1b, decisão Q7 do concept). Apagar um registro vinculado deixaria em
identity uma conta órfã, com e-mail ocupado e sem registro que a aponte — e
faria de R15 um segundo caminho para "cortar acesso", com semântica diferente
de R13. A recusa é deliberadamente diferente de L-E5: a referência aqui é **de
saída** (o registro aponta para identity), e nenhuma FK a representa (ADR
3.5.0004). Vale para vinculado ativo **e** desligado: o vínculo permanece no
desligamento, então o caminho é desligar, e o registro fica — com a história e
o `user_id`.

**A recusa vale duas vezes, e as duas são necessárias** (issue #108, ADR
0.0.0013). Este use case recusa pela entidade que leu — é o caminho comum, e
não chama `delete` (ADR 3.5.0003 §1b). Mas a leitura e a remoção são duas
operações: um R17 que vincula entre elas passaria por esta checagem. Por isso o
port repete a guarda sobre o **gravado**, atômica com a escrita (`L-DEL-LINK`),
e o `EmployeeHasLoginError` dele sobe cru, como o do caminho comum.
"""

from restaurant_hub.features.staff.application.dtos.commands import DeleteEmployeeCommand
from restaurant_hub.features.staff.application.errors import (
    EmployeeHasLoginError,
    EmployeeInUseError,
    EmployeeNotFoundError,
)
from restaurant_hub.features.staff.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STAFF,
    AccessGuard,
)
from restaurant_hub.features.staff.application.ports.out.employee_repository import (
    EmployeeRepository,
)
from restaurant_hub.features.staff.application.ports.out.record_references import (
    EmployeeReferences,
)


class DeleteEmployeeUseCase:
    """Remove definitivamente o registro de um funcionário."""

    def __init__(
        self,
        employees: EmployeeRepository,
        references: tuple[EmployeeReferences, ...],
        guard: AccessGuard,
    ) -> None:
        self._employees = employees
        self._references = references
        self._guard = guard

    def execute(self, command: DeleteEmployeeCommand) -> None:
        """Remove o registro.

        Raises:
            EmployeeNotFoundError: registro inexistente **no endereço (tenant + unidade)**.
            EmployeeHasLoginError: o registro tem login vinculado — desligue-o
                (ADR 3.5.0003 §1b). Antes de qualquer `delete` quando o
                vínculo já estava na leitura; levantado **pelo port** quando um
                R17 vincula entre a leitura e a remoção (`L-DEL-LINK`, #108).
            EmployeeInUseError: a escala ou o ponto ainda cita o registro (L-E5);
                o caminho é desligá-lo.
        """
        # (0) Autorização do alvo do command, antes de qualquer outra instrução
        # (ADR 3.7.0001 §4). A exceção do guard sobe crua (L-AG2).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STAFF,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        employee = self._employees.find_by_id(
            command.tenant_id, command.unit_id, command.employee_id
        )
        if employee is None:
            raise EmployeeNotFoundError(command.employee_id)
        if employee.user_id is not None:
            raise EmployeeHasLoginError(employee.id)
        if any(
            source.is_employee_referenced(command.tenant_id, command.unit_id, command.employee_id)
            for source in self._references
        ):
            raise EmployeeInUseError(command.employee_id)
        self._employees.delete(command.tenant_id, command.unit_id, command.employee_id)
