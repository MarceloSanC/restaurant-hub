"""Use case `delete_employee` — remoção definitiva (Task 12).

O irmão duro de `deactivate_employee`: aqui a história some. Existe para o
cadastro criado por engano, não para quem saiu da equipe.

O teste que mais importa é o da **guarda de uso** (issue #194): registro citado pela
escala ou pelo ponto não chega ao `delete`.
"""

from datetime import datetime
from decimal import Decimal

import pytest

from restaurant_hub.features.staff.application.dtos.commands import (
    DeactivateEmployeeCommand,
    DeleteEmployeeCommand,
)
from restaurant_hub.features.staff.application.dtos.queries import ListEmployeesQuery
from restaurant_hub.features.staff.application.errors import (
    EmployeeHasLoginError,
    EmployeeInUseError,
    EmployeeNotFoundError,
    StaffApplicationError,
)
from restaurant_hub.features.staff.application.ports.out.record_references import (
    EmployeeReferences,
)
from restaurant_hub.features.staff.application.use_cases.deactivate_employee import (
    DeactivateEmployeeUseCase,
)
from restaurant_hub.features.staff.application.use_cases.delete_employee import (
    DeleteEmployeeUseCase,
)
from restaurant_hub.features.staff.application.use_cases.list_employees import (
    ListEmployeesUseCase,
)
from restaurant_hub.features.staff.domain.entities.employee import Employee
from restaurant_hub.features.staff.domain.entities.job_function import JobFunction
from restaurant_hub.features.staff.domain.exceptions.errors import StaffError
from restaurant_hub.features.staff.domain.value_objects.identifiers import (
    EmployeeId,
    JobFunctionId,
    TenantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.staff.domain.value_objects.unavailability_period import (
    UnavailabilityPeriod,
)
from restaurant_hub.features.staff.domain.value_objects.workload_profile import FixedSchedule
from tests.fakes.features.staff.in_memory_employee_repository import InMemoryEmployeeRepository
from tests.fakes.features.staff.in_memory_identity_gateway import InMemoryIdentityGateway
from tests.fakes.features.staff.in_memory_record_references import InMemoryRecordReferences
from tests.fakes.features.staff.in_memory_staff_store import StaffFakes, staff_repositories
from tests.fakes.features.staff.stub_access_guards import TEST_ACTOR, PermissiveAccessGuard

pytestmark = pytest.mark.unit

_A = TenantId("tenant-a")
_B = TenantId("tenant-b")
_U1 = UnitId("u1")
_U2 = UnitId("u2")
_E1 = EmployeeId("e1")
_F1 = JobFunctionId("f1")
_F2 = JobFunctionId("f2")
_PERIODO = UnavailabilityPeriod(
    start=datetime(2026, 8, 3, 8, 0),
    end=datetime(2026, 8, 3, 12, 0),
)


def _fakes() -> StaffFakes:
    fakes = staff_repositories()
    fakes.job_functions.add(JobFunction(id=_F1, tenant_id=_A, name="Cozinheiro"))
    fakes.job_functions.add(JobFunction(id=_F2, tenant_id=_A, name="Chapeiro"))
    return fakes


def _grava(
    fakes: StaffFakes,
    *,
    id_: EmployeeId = _E1,
    funcoes: frozenset[JobFunctionId] = frozenset({_F1}),
    periodos: tuple[UnavailabilityPeriod, ...] = (),
    active: bool = True,
) -> None:
    fakes.employees.add(
        Employee(
            id=id_,
            tenant_id=_A,
            unit_id=_U1,
            name="Maria",
            workload_profile=FixedSchedule(weekly_hours=Decimal("44")),
            shift_preference=None,
            job_function_ids=funcoes,
            unavailabilities=periodos,
            active=active,
        )
    )


def _apagar(fakes: StaffFakes, *vizinhos: EmployeeReferences) -> DeleteEmployeeUseCase:
    return DeleteEmployeeUseCase(fakes.employees, vizinhos, guard=PermissiveAccessGuard())


def test_remove_o_registro_definitivamente() -> None:
    fakes = _fakes()
    _grava(fakes)
    _apagar(fakes).execute(
        DeleteEmployeeCommand(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=_E1)
    )
    assert fakes.employees.find_by_id(_A, _U1, _E1) is None


def test_o_removido_some_das_duas_listagens() -> None:
    """Diferente do desligado, que só some de uma."""
    fakes = _fakes()
    _grava(fakes)
    _apagar(fakes).execute(
        DeleteEmployeeCommand(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=_E1)
    )
    listar = ListEmployeesUseCase(fakes.employees, guard=PermissiveAccessGuard())
    assert listar.execute(ListEmployeesQuery(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1)) == ()
    assert (
        listar.execute(
            ListEmployeesQuery(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, include_inactive=True)
        )
        == ()
    )


def test_remover_desligado_tambem_funciona() -> None:
    """Apagar é ortogonal a desligar: o desligado é removível como qualquer um."""
    fakes = _fakes()
    _grava(fakes)
    DeactivateEmployeeUseCase(
        fakes.employees, InMemoryIdentityGateway(), guard=PermissiveAccessGuard()
    ).execute(
        DeactivateEmployeeCommand(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=_E1)
    )
    _apagar(fakes).execute(
        DeleteEmployeeCommand(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=_E1)
    )
    assert fakes.employees.find_by_id(_A, _U1, _E1) is None


def test_remover_libera_a_funcao_que_o_registro_bloqueava() -> None:
    """O contrapositivo da guarda de L-JF3: sem referenciador, a função sai."""
    fakes = _fakes()
    _grava(fakes)
    _apagar(fakes).execute(
        DeleteEmployeeCommand(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=_E1)
    )
    assert fakes.employees.exists_by_job_function(_A, _F1) is False


def test_registro_inexistente_e_not_found_sem_tentar_apagar() -> None:
    fakes = _fakes()
    antes = len(fakes.store.calls)
    with pytest.raises(EmployeeNotFoundError):
        _apagar(fakes).execute(
            DeleteEmployeeCommand(
                actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=EmployeeId("fantasma")
            )
        )
    assert "employees.delete" not in fakes.store.calls[antes:]


def test_registro_de_outro_tenant_e_not_found_e_nao_e_removido() -> None:
    fakes = _fakes()
    _grava(fakes)
    antes = len(fakes.store.calls)

    with pytest.raises(EmployeeNotFoundError):
        _apagar(fakes).execute(
            DeleteEmployeeCommand(actor=TEST_ACTOR, tenant_id=_B, unit_id=_U1, employee_id=_E1)
        )

    assert "employees.delete" not in fakes.store.calls[antes:]
    assert fakes.employees.find_by_id(_A, _U1, _E1) is not None


@pytest.mark.parametrize(
    "cenario",
    ["ativo", "desligado", "varias-funcoes", "com-indisponibilidade", "completo"],
)
def test_registro_que_ninguem_cita_sai_seja_qual_for_o_seu_estado(cenario: str) -> None:
    """O que o registro tem dentro ou aponta para fora não o prende: só quem o cita."""
    fakes = _fakes()
    configuracoes = {
        "ativo": {},
        "desligado": {"active": False},
        "varias-funcoes": {"funcoes": frozenset({_F1, _F2})},
        "com-indisponibilidade": {"periodos": (_PERIODO,)},
        "completo": {
            "active": False,
            "funcoes": frozenset({_F1, _F2}),
            "periodos": (_PERIODO,),
        },
    }
    _grava(fakes, **configuracoes[cenario])  # type: ignore[arg-type]

    _apagar(fakes, InMemoryRecordReferences(), InMemoryRecordReferences()).execute(
        DeleteEmployeeCommand(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=_E1)
    )
    assert fakes.employees.find_by_id(_A, _U1, _E1) is None


# --- Issue #194: registro citado pela escala ou pelo ponto (L-E5) -------------


@pytest.mark.parametrize("quem_cita", [0, 1], ids=["primeiro-vizinho", "segundo-vizinho"])
@pytest.mark.parametrize("active", [True, False], ids=["ativo", "desligado"])
def test_registro_citado_por_qualquer_vizinho_nao_chega_ao_delete(
    quem_cita: int, active: bool
) -> None:
    """Basta um vizinho citar. O desligado também fica: é ele que a escala antiga nomeia."""
    fakes = _fakes()
    _grava(fakes, active=active)
    vizinhos = (InMemoryRecordReferences(), InMemoryRecordReferences())
    vizinhos[quem_cita].cite_employee(_A, _U1, _E1)
    antes = len(fakes.store.calls)

    with pytest.raises(EmployeeInUseError) as excinfo:
        _apagar(fakes, *vizinhos).execute(
            DeleteEmployeeCommand(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=_E1)
        )

    assert "desligue-o" in str(excinfo.value)
    assert fakes.store.calls[antes:] == ["employees.find_by_id"]
    assert fakes.employees.find_by_id(_A, _U1, _E1) is not None


def test_citacao_de_outro_registro_nao_bloqueia() -> None:
    """A pergunta leva o endereço do command, inteiro: nenhuma das três partes se perde."""
    fakes = _fakes()
    _grava(fakes)
    vizinho = InMemoryRecordReferences()
    vizinho.cite_employee(_B, _U1, _E1)
    vizinho.cite_employee(_A, _U2, _E1)
    vizinho.cite_employee(_A, _U1, EmployeeId("colega"))

    _apagar(fakes, vizinho).execute(
        DeleteEmployeeCommand(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=_E1)
    )

    assert fakes.employees.find_by_id(_A, _U1, _E1) is None


def test_registro_inexistente_nao_consulta_os_vizinhos() -> None:
    """404 antes de 409: a recusa não confirma o uso de um registro que não se alcança."""
    fakes = _fakes()
    vizinho = InMemoryRecordReferences()
    vizinho.cite_employee(_A, _U1, _E1)

    with pytest.raises(EmployeeNotFoundError):
        _apagar(fakes, vizinho).execute(
            DeleteEmployeeCommand(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=_E1)
        )

    assert vizinho.calls == []


def test_login_vinculado_precede_a_guarda_de_uso() -> None:
    """Com os dois motivos, responde o do login, que já era o contrato (ADR 3.5.0003 §1b)."""
    fakes = _fakes()
    _grava(fakes)
    fakes.employees.link_login(_A, _U1, _E1, UserId("login-1"))
    vizinho = InMemoryRecordReferences()
    vizinho.cite_employee(_A, _U1, _E1)

    with pytest.raises(EmployeeHasLoginError):
        _apagar(fakes, vizinho).execute(
            DeleteEmployeeCommand(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=_E1)
        )

    assert vizinho.calls == []


# --- CA11: o endereço do funcionário tem três partes (ADR 3.4.0007) ----------
#
# **O que estes testes matam.** Antes da Stage 3.4 o use case resolvia o
# registro por `(tenant_id, employee_id)`, e a unidade do path só era conferida
# contra o **ator** — nunca contra o **registro**. Um gerente da unidade A
# alcançava qualquer funcionário do mesmo restaurante pondo a própria unidade no
# endereço. Se algum use case voltar a resolver por `(tenant, id)`, o registro é
# encontrado apesar da unidade alheia e a escrita acontece.
#
# A asserção sobre `fakes.store.calls` é o que dá poder ao teste: `pytest.raises`
# sozinho não distingue "não encontrou porque a unidade não bate" de "não
# encontrou por outro motivo e nada mais foi tentado". A conduta esperada é
# **exatamente** uma chamada — o lookup — e nenhuma escrita depois dela.


def test_ca11_remocao_com_unidade_alheia_nao_alcanca_o_registro() -> None:
    """O `delete` nem chega a ser tentado — e o registro sobrevive intacto."""
    fakes = _fakes()
    _grava(fakes)
    antes = len(fakes.store.calls)

    with pytest.raises((StaffError, StaffApplicationError)) as excecao:
        _apagar(fakes).execute(
            DeleteEmployeeCommand(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U2, employee_id=_E1)
        )
    assert type(excecao.value) is EmployeeNotFoundError

    assert fakes.store.calls[antes:] == ["employees.find_by_id"]
    assert fakes.employees.find_by_id(_A, _U1, _E1) is not None


# ---------------------------------------------------------------------------
# Stage 3.5 — R15 recusa registro com login (ADR 3.5.0003 §1b, Q7 do concept)
# ---------------------------------------------------------------------------


def _vincula(fakes: StaffFakes, *, depois_desliga: bool) -> None:
    """Vincula pelo caminho real — e, se pedido, desliga **depois** (a ordem legítima).

    Desligado não recebe login (`TerminatedEmployeeLoginError`); um registro
    vinculado e desligado só existe por vínculo seguido de desligamento, que é
    justamente o estado em que R15 continua recusando.
    """
    fakes.employees.link_login(_A, _U1, _E1, UserId("login-1"))
    if depois_desliga:
        vinculado = fakes.employees.find_by_id(_A, _U1, _E1)
        assert vinculado is not None
        fakes.employees.deactivate(
            _A, _U1, _E1, expected_user_id=vinculado.user_id, expected_active=True
        )


@pytest.mark.parametrize("active", [True, False], ids=["ativo", "desligado"])
def test_remover_vinculado_e_recusado_antes_de_qualquer_delete(active: bool) -> None:
    """Vale para ativo **e** desligado: o vínculo permanece no desligamento."""
    fakes = _fakes()
    _grava(fakes)
    _vincula(fakes, depois_desliga=not active)
    antes = len(fakes.store.calls)

    with pytest.raises(EmployeeHasLoginError) as excinfo:
        _apagar(fakes).execute(
            DeleteEmployeeCommand(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=_E1)
        )

    assert type(excinfo.value) is EmployeeHasLoginError
    assert "desligue-o" in str(excinfo.value)
    assert "employees.delete" not in fakes.store.calls[antes:]
    assert fakes.store.calls[antes:] == ["employees.find_by_id"]
    relido = fakes.employees.find_by_id(_A, _U1, _E1)
    assert relido is not None
    assert relido.user_id == UserId("login-1")
    assert relido.active is active


def test_remover_sem_login_continua_removendo() -> None:
    """A suíte da 3.2 acima é a prova de não-regressão; este é o contraste direto."""
    fakes = _fakes()
    _grava(fakes)

    _apagar(fakes).execute(
        DeleteEmployeeCommand(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=_E1)
    )

    assert fakes.employees.find_by_id(_A, _U1, _E1) is None


def test_inexistente_precede_a_guarda_de_login() -> None:
    """404 antes de 409: o endereço vem primeiro (concept §6 precedência)."""
    fakes = _fakes()

    with pytest.raises(EmployeeNotFoundError):
        _apagar(fakes).execute(
            DeleteEmployeeCommand(
                actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=EmployeeId("nao-existe")
            )
        )


# ---------------------------------------------------------------------------
# Issue #108 — R17 entre a leitura e a remoção não deixa conta órfã
# ---------------------------------------------------------------------------


class _R17VinculaDepoisDaLeitura(InMemoryEmployeeRepository):
    """Fake do mesmo store cuja leitura é seguida, uma vez, de um R17 concorrente.

    É o entrelace da issue em memória: o use case lê o registro **sem** vínculo,
    e o vínculo é gravado antes de ele chamar `delete`. Sobre o mesmo store do
    par (`fakes.store`), então não abre a divergência de stores que
    `staff_repositories` existe para impedir.
    """

    def __init__(self, fakes: StaffFakes, login: UserId) -> None:
        super().__init__(fakes.store)
        self._login: UserId | None = login

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, employee_id: EmployeeId
    ) -> Employee | None:
        lido = super().find_by_id(tenant_id, unit_id, employee_id)
        if self._login is not None:
            self.link_login(tenant_id, unit_id, employee_id, self._login)
            self._login = None
        return lido


def test_issue_108_vinculo_gravado_depois_da_leitura_recusa_a_remocao() -> None:
    """A recusa do port (`L-DEL-LINK`) sobe crua, e o registro e o vínculo ficam.

    O use case decidiu "sem login" pela entidade lida e chamou `delete`; quem
    recusa é o port, sobre o gravado. Antes da #108 o registro sumia e a conta
    criada pelo R17 ficava órfã.
    """
    fakes = _fakes()
    _grava(fakes)
    repositorio = _R17VinculaDepoisDaLeitura(fakes, UserId("login-do-r17"))
    antes = len(fakes.store.calls)

    with pytest.raises(EmployeeHasLoginError):
        DeleteEmployeeUseCase(repositorio, (), guard=PermissiveAccessGuard()).execute(
            DeleteEmployeeCommand(actor=TEST_ACTOR, tenant_id=_A, unit_id=_U1, employee_id=_E1)
        )

    assert fakes.store.calls[antes:] == [
        "employees.find_by_id",
        "employees.link_login",
        "employees.delete",
    ], "o entrelace não aconteceu na ordem da corrida"
    relido = fakes.employees.find_by_id(_A, _U1, _E1)
    assert relido is not None, "o registro vinculado foi removido — conta órfã"
    assert relido.user_id == UserId("login-do-r17")
