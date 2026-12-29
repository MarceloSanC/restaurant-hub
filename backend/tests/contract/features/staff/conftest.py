"""Fixtures do contrato de staff — a MESMA suíte contra o fake e contra o Postgres.

Este arquivo é o mecanismo que a Stage 3.2 encomendou à 3.3. Lá, as doze leis
foram escritas como especificação nas docstrings dos ports e travadas contra um
**único** implementador (o par de fakes); aqui elas passam a valer para os dois,
com **um corpo de teste só**. Leis verificadas contra um implementador só são
leis não verificadas — foi assim que o BC identity acumulou a dívida que a 2.3
teve de retroagir (ADR 2.3.0003).

**As suítes foram MOVIDAS, não copiadas** (`git mv`, ADR 3.3.0007). A skill
`pytest-with-fakes` é literal — "don't duplicate contract tests inside unit
(defeats the point: the contract is single)" — e duas cópias divergem no dia em
que só uma for editada. O `git log --follow` continua alcançando a história de
por que cada lei existe, que é o entregável de maior valor herdado da 3.2.

**Por que os dois repositórios vêm num pacote só** (`RepositoriosDeStaff`), em
vez de uma fixture por port: L-JF3 (remoção guardada) e L-E4 (validade
referencial) falam de dados que vivem **no outro agregado**. Um par montado
sobre stores — ou bancos — diferentes as satisfaria **vacuamente**: a remoção não
enxergaria referenciador nenhum e a resolução não encontraria função nenhuma. É
o mesmo raciocínio do conftest de identity, e o mesmo do docstring de
`InMemoryStaffStore`.

**Por que um holder novo, e não `StaffFakes`.** `StaffFakes` tipa
`store: InMemoryStaffStore` — um campo que o par real **não tem** e não pode
ter. Reusá-lo obrigaria o ramo `postgres` a inventar um store falso só para
preencher o campo, ou o corpo do teste a saber qual implementação está usando.
O holder novo carrega só o que é comum: os dois `Protocol`.

**O que fica de fora, explicitamente:** `store.calls`, a instrumentação
fake-only que os critérios "não tocou o port" da 3.2 usam. Verificado por grep:
**nenhum** dos testes movidos a usa — os que a usam ficaram em
`tests/unit/features/staff/application/`, que é onde eles pertencem. Um contrato
que exigisse `calls` do adapter real estaria inventando requisito, e é o mesmo
critério da CA16 de identity.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.identity.application.dtos.credentials import UserCredentials
from restaurant_hub.features.identity.application.errors import (
    InvitationNotSentError,
    RestaurantNotFoundError,
    UnitNotFoundError,
)
from restaurant_hub.features.identity.application.facade import IdentityFacade
from restaurant_hub.features.identity.application.use_cases.find_account_by_email import (
    FindAccountByEmailUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_account_role import (
    GetAccountRoleUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_login_emails import (
    GetLoginEmailsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.provision_account import (
    ProvisionAccountUseCase,
)
from restaurant_hub.features.identity.application.use_cases.revoke_all_sessions import (
    RevokeAllSessionsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.send_invitation import (
    SendInvitationUseCase,
)
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.exceptions.errors import CrossTenantError
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    UnitId as IdentityUnitId,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    UserId as IdentityUserId,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.features.identity.domain.value_objects.unit_membership import (
    UnitMembership,
)
from restaurant_hub.features.scheduling.adapters.out.postgres.schedule_repository import (
    PostgresScheduleRepository,
)
from restaurant_hub.features.scheduling.application.facade import ScheduleUsageFacade
from restaurant_hub.features.staff.adapters.out.identity.local_identity_gateway import (
    LocalIdentityGateway,
)
from restaurant_hub.features.staff.adapters.out.postgres.employee_repository import (
    PostgresEmployeeRepository,
)
from restaurant_hub.features.staff.adapters.out.postgres.job_function_repository import (
    PostgresJobFunctionRepository,
)
from restaurant_hub.features.staff.adapters.out.scheduling.local_schedule_references import (
    LocalScheduleReferences,
)
from restaurant_hub.features.staff.adapters.out.timeclock.local_clock_link_references import (
    LocalClockLinkReferences,
)
from restaurant_hub.features.staff.application.ports.out.employee_repository import (
    EmployeeRepository,
)
from restaurant_hub.features.staff.application.ports.out.identity_gateway import (
    IdentityGateway,
    LoginDelivery,
)
from restaurant_hub.features.staff.application.ports.out.job_function_repository import (
    JobFunctionRepository,
)
from restaurant_hub.features.staff.application.ports.out.record_references import (
    EmployeeReferences,
    JobFunctionReferences,
)
from restaurant_hub.features.staff.domain.value_objects.identifiers import (
    EmployeeId,
    JobFunctionId,
    TenantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.timeclock.adapters.out.postgres.clock_person_link_repository import (
    PostgresClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.application.facade import ClockLinkUsageFacade
from restaurant_hub.shared.application.ports.out.email_sender import EmailMessage
from tests.conftest import truncar_tudo
from tests.contract.features.staff.support import link_to_the_clock, schedule_demanding
from tests.fakes.features.identity.fake_password_hasher import FakePasswordHasher
from tests.fakes.features.identity.fake_setup_token_issuer import FakeSetupTokenIssuer
from tests.fakes.features.identity.in_memory_password_setup_token_repository import (
    InMemoryPasswordSetupTokenRepository,
)
from tests.fakes.features.identity.in_memory_restaurant_repository import (
    InMemoryRestaurantRepository,
)
from tests.fakes.features.identity.in_memory_session_repository import (
    InMemorySessionRepository,
)
from tests.fakes.features.identity.in_memory_unit_of_work import InMemoryUnitOfWork
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository
from tests.fakes.features.staff.in_memory_identity_gateway import (
    FakeInvitationNotSent,
    FakeTenantUnknown,
    FakeUnitOfAnotherTenant,
    FakeUnitUnknown,
    InMemoryIdentityGateway,
)
from tests.fakes.features.staff.in_memory_record_references import InMemoryRecordReferences
from tests.fakes.features.staff.in_memory_staff_store import staff_repositories
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator

# As implementações sobre as quais a suíte inteira roda. **Constante nomeada, e
# não literal dentro de `params`**, porque é sobre ela que
# `test_no_implementation_branching.py` assere: retirar `"postgres"` daqui faria
# a suíte voltar a exercitar uma implementação só, e o sintoma seria o melhor
# possível — tudo verde, metade do contrato não verificada.
IMPLEMENTACOES = ("fake", "postgres")


@dataclass(frozen=True)
class RepositoriosDeStaff:
    """O par de repositórios de uma mesma implementação.

    O corpo do teste recebe isto e **não sabe** se está falando com dicionários
    em memória ou com o PostgreSQL. Essa ignorância é o ponto: qualquer `if`
    sobre a implementação transformaria o teste de contrato em dois testes
    diferentes que apenas se parecem — e é isso que
    `test_no_implementation_branching.py` verifica por AST.
    """

    job_functions: JobFunctionRepository
    employees: EmployeeRepository


@pytest.fixture(params=IMPLEMENTACOES)
def repos(request: pytest.FixtureRequest) -> RepositoriosDeStaff:
    """Parametriza a suíte inteira sobre as duas implementações do contrato.

    **É aqui que a Stage cobra o seu objetivo.** As doze leis mais `L-ORD` foram
    escritas na 3.2 como especificação nas docstrings dos ports e travadas contra
    um implementador só; a partir desta linha elas valem para os dois, com **um
    corpo de teste só**. Lei verificada contra um implementador só é lei não
    verificada — foi assim que identity acumulou a dívida que a 2.3 retroagiu
    (ADR 2.3.0003).

    O id do parâmetro aparece no nome do teste (`[fake]` / `[postgres]`), então
    uma divergência é lida direto no output: **o mesmo teste** passa numa
    implementação e falha na outra. É o sintoma que a 2.3 não teve.

    Os dois adapters são construídos sobre o **mesmo** `Engine` — a razão está no
    docstring do módulo: L-JF3 e L-E4 falam de dados que vivem no outro agregado,
    e um par montado sobre bancos diferentes as satisfaria vacuamente.
    """
    if request.param == "fake":
        fakes = staff_repositories()
        return RepositoriosDeStaff(
            job_functions=fakes.job_functions,
            employees=fakes.employees,
        )

    if request.param == "postgres":
        # `engine` vem de `tests/conftest.py` e **falha alto** quando o Postgres
        # não está no ar (ADR 2.3.0001) — o contrato herda a exigência, e é o que
        # impede a suíte de reportar verde por não ter olhado.
        #
        # A limpeza é no **setup**, e não no teardown — convenção do projeto
        # inteiro (`tests/integration/conftest.py`, `tests/e2e/.../conftest.py` e
        # o conftest de contrato de identity fazem o mesmo). Cada suíte garante o
        # banco vazio de que **ela** precisa, em vez de confiar na higiene da
        # anterior; o preço é que o último teste da sessão deixa linhas gravadas,
        # o que é inócuo porque nenhuma suíte pressupõe banco limpo na entrada
        # sem truncar. Simetrizar só aqui tornaria este arquivo o único
        # divergente — e a divergência é que confunde.
        engine: Engine = request.getfixturevalue("engine")
        truncar_tudo(engine)
        return RepositoriosDeStaff(
            job_functions=PostgresJobFunctionRepository(engine),
            employees=PostgresEmployeeRepository(engine),
        )

    # Levantar — em vez de deixar a função cair no `None` implícito — é o que
    # impede um parâmetro novo em `IMPLEMENTACOES` de produzir uma suíte que roda
    # contra nada e reporta verde.
    raise AssertionError(f"implementação desconhecida no contrato de staff: {request.param!r}")


# ---------------------------------------------------------------------------
# Stage 3.5 — o contrato do `IdentityGateway` (concept 3.5 §4, L-IG1…L-IG4)
# ---------------------------------------------------------------------------
#
# Mesma disciplina do par de repositórios, com uma diferença que a forma do
# holder carrega: as leis do gateway falam de efeitos que **só o outro lado da
# fronteira enxerga** (o papel do `User` criado, a membership, o token que redime
# o login) e de cenários que cada implementação produz **do seu jeito** (e-mail já
# usado; unidade inexistente; envio que falha). Um corpo de teste que soubesse
# como cada lado produz o cenário estaria ramificando por implementação — e é
# isso que `test_no_implementation_branching.py` proíbe. Por isso o holder leva,
# além do gateway, **funções de observação e de arranjo**: o corpo chama
# `holder.email_ja_usado(...)` e assere o efeito; quem sabe se isso significa
# "acrescentar ao set do fake" ou "semear um User no repositório de identity" é
# este arquivo, que é onde a ramificação **deve** existir.
#
# `IMPLEMENTACOES_DO_GATEWAY` é constante própria: `IMPLEMENTACOES` (acima) fixa
# as implementações do par de repositórios e é asserida exata pelo módulo de
# CA2; misturar as duas listas faria uma asserção sobre repositórios reprovar
# por causa do gateway. `"real"` é o `LocalIdentityGateway` sobre a fachada de
# identity montada sobre os **fakes de identity** — sem banco: o contrato é
# sobre a **tradução**, não sobre a persistência (que tem contrato próprio).
IMPLEMENTACOES_DO_GATEWAY = ("fake", "real")


@dataclass(frozen=True)
class CenarioCru:
    """Um cenário de L-IG2 "sobe cru": qual argumento, com que valor, e o tipo que sobe.

    O corpo do teste recebe **o tipo esperado** em vez da instância porque, do
    lado real, a instância é criada por identity no ato — ninguém a tem antes.
    O que as duas implementações têm em comum é o **tipo** que atravessa. E
    recebe o **nome do argumento** (`"tenant_id"` ou `"unit_id"`) para não ter
    de decidir, por si, que argumento carrega o valor — decidir seria ramificar.
    """

    argumento: str
    valor: str
    tipo_esperado: type[Exception]


@dataclass(frozen=True)
class GatewaySobContrato:
    """O gateway de uma implementação mais o que o contrato precisa ver e arranjar.

    Attributes:
        gateway: a implementação sob contrato (fake ou real).
        tenant_id: um restaurante que **existe** deste lado.
        unit_id: uma unidade **desse** restaurante que existe deste lado.
        login_role_of: o papel do login criado — o fake responde `"employee"`
            por definição (L-IG1 diz que o papel é do port); o real lê o `User`.
        login_name_of: o nome com que o login nasceu (issue #437).
        login_scope_of: `(tenant_id, unit_ids)` do login criado — L-IG1, metade
            do escopo: o real lê o `User` e as memberships; o fake, o ledger.
        token_redeems: se `setup_link` redime **aquele** `user_id`.
        entregue_em_maos: se o login foi provisionado para entrega em mãos —
            observável no real pelo prazo do token (concept D9), no fake pelo
            ledger.
        foi_revogado: se `revoke_login_sessions` alcançou o login.
        enviados_para: os links enviados para um e-mail, na ordem.
        email_ja_usado: **arranjo** — faz o e-mail passar a estar em uso.
        emails_invalidos: **arranjo** — devolve **todos** os e-mails que este
            lado recusa (inclusive o do byte NUL, D8), não um representante.
        unidade_inexistente / unidade_de_outro_tenant / tenant_inexistente:
            **arranjo** — devolvem o valor que produz a falha crua e o tipo que
            sobe deste lado.
        envio_falha: **arranjo** — faz o próximo envio falhar e devolve o tipo que
            sobe do gateway. Recebe o texto com que o **provedor** falharia — o
            pior caso, com destinatário e link (issue #175): o real arma o
            `EmailSender` com ele, e o que sobe é a `InvitationNotSentError` de
            identity; o fake, que já modela identity, levanta a sua sentinela.
        login_de_outro_papel: **arranjo** (Stage 3.8, L-IG5) — cria deste lado um
            login **conhecido** do papel dado como **valor** (`"owner"`,
            `"manager"`, `"hr"`, `"platform_admin"`) e devolve o id dele.
        consulta_de_papel_falha: **arranjo** (L-IG5) — faz a próxima consulta de
            papel levantar a instância dada.
    """

    gateway: IdentityGateway
    tenant_id: TenantId
    unit_id: UnitId
    login_role_of: Callable[[UserId], str | None]
    login_name_of: Callable[[UserId], str | None]
    login_scope_of: Callable[[UserId], tuple[str, tuple[str, ...]] | None]
    token_redeems: Callable[[UserId, str], bool]
    entregue_em_maos: Callable[[UserId], bool]
    foi_revogado: Callable[[UserId], bool]
    enviados_para: Callable[[str], list[str]]
    email_ja_usado: Callable[[str], None]
    emails_invalidos: Callable[[], tuple[str, ...]]
    unidade_inexistente: Callable[[], CenarioCru]
    unidade_de_outro_tenant: Callable[[], CenarioCru]
    tenant_inexistente: Callable[[], CenarioCru]
    envio_falha: Callable[[str], type[Exception]]
    login_de_outro_papel: Callable[[str], UserId]
    consulta_de_papel_falha: Callable[[Exception], None]
    conta_existente: Callable[[str, str, tuple[str, ...]], UserId]
    conta_em_outro_tenant: Callable[[str], UserId]
    consulta_de_conta_falha: Callable[[Exception], None]


def _gateway_fake() -> GatewaySobContrato:
    fake = InMemoryIdentityGateway()
    tenant = TenantId("tenant-contrato")
    unidade = UnitId("unidade-contrato")

    def unidade_inexistente() -> CenarioCru:
        fantasma = UnitId("unidade-fantasma")
        fake.raw_errors_by_unit[fantasma] = FakeUnitUnknown()
        return CenarioCru(argumento="unit_id", valor=fantasma, tipo_esperado=FakeUnitUnknown)

    def unidade_de_outro_tenant() -> CenarioCru:
        alheia = UnitId("unidade-alheia")
        fake.raw_errors_by_unit[alheia] = FakeUnitOfAnotherTenant()
        return CenarioCru(argumento="unit_id", valor=alheia, tipo_esperado=FakeUnitOfAnotherTenant)

    def tenant_inexistente() -> CenarioCru:
        fantasma = TenantId("tenant-fantasma")
        fake.raw_errors_by_tenant[fantasma] = FakeTenantUnknown()
        return CenarioCru(argumento="tenant_id", valor=fantasma, tipo_esperado=FakeTenantUnknown)

    def emails_invalidos() -> tuple[str, ...]:
        recusados = ("nao-e-email", "nul\x00@dentro.com")
        fake.invalid_emails.update(recusados)
        return recusados

    def envio_falha(_eco_do_provedor: str) -> type[Exception]:
        fake.fail_send_with = FakeInvitationNotSent()
        return FakeInvitationNotSent

    # O fake não guarda o papel dos logins de outro papel — só que não são de
    # funcionário. O holder lembra o valor pedido, para `login_role_of` responder.
    papeis_de_outro: dict[UserId, str] = {}

    def login_de_outro_papel(papel: str) -> UserId:
        user_id = UserId(f"outro-papel-{len(papeis_de_outro) + 1}")
        fake.seed_login_of_other_role(user_id, tenant_id=tenant, unit_id=unidade)
        papeis_de_outro[user_id] = papel
        return user_id

    def consulta_de_papel_falha(excecao: Exception) -> None:
        fake.fail_role_query_with = excecao

    def conta_existente(email: str, papel: str, unidades: tuple[str, ...]) -> UserId:
        # Espelha a regra de identity: sem tenant só o platform_admin, que não tem
        # membership; o dono alcança todas as unidades sem membership.
        user_id = UserId(f"conta-{len(fake.accounts) + 1}")
        sem_tenant = papel == "platform_admin"
        fake.seed_account(
            user_id,
            email=email,
            tenant_id=None if sem_tenant else tenant,
            unit_ids=frozenset(UnitId(u) for u in unidades),
            every_unit=papel == "owner",
            employee=papel == "employee",
        )
        return user_id

    def conta_em_outro_tenant(email: str) -> UserId:
        user_id = UserId(f"conta-alheia-{len(fake.accounts) + 1}")
        fake.seed_account(
            user_id,
            email=email,
            tenant_id=TenantId("tenant-alheio"),
            unit_ids=frozenset({UnitId("unidade-alheia")}),
        )
        return user_id

    def consulta_de_conta_falha(excecao: Exception) -> None:
        fake.fail_account_query_with = excecao

    def login_role_of(user_id: UserId) -> str | None:
        if user_id in papeis_de_outro:
            return papeis_de_outro[user_id]
        return "employee" if user_id in fake.logins else None

    return GatewaySobContrato(
        gateway=fake,
        tenant_id=tenant,
        unit_id=unidade,
        login_role_of=login_role_of,
        login_name_of=lambda user_id: fake.logins[user_id].name,
        login_scope_of=lambda user_id: (
            (str(fake.logins[user_id].tenant_id), (str(fake.logins[user_id].unit_id),))
            if user_id in fake.logins
            else None
        ),
        token_redeems=lambda user_id, link: (
            user_id in fake.logins and fake.logins[user_id].setup_link == link
        ),
        entregue_em_maos=lambda user_id: fake.logins[user_id].delivery is LoginDelivery.LINK,
        foi_revogado=lambda user_id: user_id in fake.revoked,
        enviados_para=lambda email: [link for (para, link) in fake.sent if para == email],
        email_ja_usado=fake.used_emails.add,
        emails_invalidos=emails_invalidos,
        unidade_inexistente=unidade_inexistente,
        unidade_de_outro_tenant=unidade_de_outro_tenant,
        tenant_inexistente=tenant_inexistente,
        envio_falha=envio_falha,
        login_de_outro_papel=login_de_outro_papel,
        consulta_de_papel_falha=consulta_de_papel_falha,
        conta_existente=conta_existente,
        conta_em_outro_tenant=conta_em_outro_tenant,
        consulta_de_conta_falha=consulta_de_conta_falha,
    )


# --- o lado real: `LocalIdentityGateway` sobre a fachada, sobre os fakes de identity

_AGORA = datetime(2026, 9, 14, 12, 0, tzinfo=UTC)
# Distintos de propósito — `entregue_em_maos` é observado pelo prazo do token.
_TTL_CONVITE = timedelta(hours=72)
_TTL_EM_MAOS = timedelta(hours=168)
_BASE_URL = "https://contrato.exemplo"


class _SessoesQueLembramRevogacoes(InMemorySessionRepository):
    """O fake de sessões, mais a memória de **quem** foi revogado.

    Um login recém-provisionado não tem sessão; `revoke_all_for_user` sobre ele
    é um no-op observável por ninguém. O que L-IG4 pede do gateway é que a
    revogação **alcance** o login — isto é, que o port de identity seja chamado
    com aquele `user_id` —, e é isso que se registra aqui.
    """

    def __init__(self) -> None:
        super().__init__()
        self.revogados: list[str] = []

    def revoke_all_for_user(self, user_id: IdentityUserId, revoked_at: datetime) -> None:
        self.revogados.append(str(user_id))
        super().revoke_all_for_user(user_id, revoked_at)


class _UsuariosArmaveis(InMemoryUserRepository):
    """O fake de usuários, com uma falha de leitura armável **depois** de montado.

    A consulta de papel (L-IG5) lê `find_by_id`; o holder arma a falha entre o
    arranjo e a chamada (`consulta_de_papel_falha`), com o grafo já montado — o
    mesmo motivo de `_EmailSenderArmavel`.
    """

    def __init__(self) -> None:
        super().__init__()
        self.falhar_com: Exception | None = None
        self.falhar_consulta_de_conta_com: Exception | None = None

    def find_by_id(self, user_id: IdentityUserId) -> User | None:
        if self.falhar_com is not None:
            raise self.falhar_com
        return super().find_by_id(user_id)

    def find_credentials_by_email(self, email: Email) -> UserCredentials | None:
        if self.falhar_consulta_de_conta_com is not None:
            raise self.falhar_consulta_de_conta_com
        return super().find_credentials_by_email(email)


class _EmailSenderArmavel:
    """Um `EmailSender` que grava o que enviou e falha sob demanda, **depois** de montado.

    `RecordingEmailSender` decide a falha na construção; o holder precisa armá-la
    entre o provisionamento e o envio (`envio_falha`), com o grafo já montado.
    """

    def __init__(self) -> None:
        self.enviadas: list[EmailMessage] = []
        self._falha: Exception | None = None

    def falhar_com(self, excecao: Exception) -> None:
        self._falha = excecao

    def send(self, message: EmailMessage) -> None:
        if self._falha is not None:
            raise self._falha
        self.enviadas.append(message)


def _link_do_corpo(corpo: str) -> str:
    """A linha do corpo que é o link — o que a pessoa clicaria."""
    return next(linha for linha in corpo.splitlines() if "definir-senha" in linha)


def _gateway_real() -> GatewaySobContrato:  # noqa: PLR0915 — um arranjo por lei do port
    users = _UsuariosArmaveis()
    restaurants = InMemoryRestaurantRepository()
    units = InMemoryUnitRepository()
    tokens = InMemoryPasswordSetupTokenRepository()
    sessoes = _SessoesQueLembramRevogacoes()
    issuer = FakeSetupTokenIssuer()
    hasher = FakePasswordHasher()
    sender = _EmailSenderArmavel()
    clock = FakeClock(_AGORA)

    tenant = TenantId("tenant-contrato")
    unidade = UnitId("unidade-contrato")
    restaurants.add(Restaurant(id=RestaurantId(tenant), name="Cantina do Contrato"))
    units.add(
        Unit(
            id=IdentityUnitId(unidade),
            restaurant_id=RestaurantId(tenant),
            name="Unidade do Contrato",
        )
    )

    fachada = IdentityFacade(
        provision_account=ProvisionAccountUseCase(
            users=users,
            restaurants=restaurants,
            units=units,
            hasher=hasher,
            tokens=tokens,
            token_issuer=issuer,
            id_generator=FakeIdGenerator(),
            clock=clock,
            invitation_ttl=_TTL_CONVITE,
            handover_ttl=_TTL_EM_MAOS,
            base_url=_BASE_URL,
            unit_of_work=InMemoryUnitOfWork(users, tokens),
        ),
        send_invitation=SendInvitationUseCase(sender),
        revoke_all_sessions=RevokeAllSessionsUseCase(sessoes, clock),
        get_account_role=GetAccountRoleUseCase(users),
        find_account_by_email=FindAccountByEmailUseCase(users),
        get_login_emails=GetLoginEmailsUseCase(users),
    )
    ocupantes = 0

    def login_role_of(user_id: UserId) -> str | None:
        usuario = users.find_by_id(IdentityUserId(user_id))
        return None if usuario is None else usuario.role.value

    def login_name_of(user_id: UserId) -> str | None:
        usuario = users.find_by_id(IdentityUserId(user_id))
        return None if usuario is None or usuario.name is None else usuario.name.value

    def login_scope_of(user_id: UserId) -> tuple[str, tuple[str, ...]] | None:
        usuario = users.find_by_id(IdentityUserId(user_id))
        if usuario is None or usuario.tenant_id is None:
            return None
        vinculos = users.list_memberships(IdentityUserId(user_id))
        return (str(usuario.tenant_id), tuple(str(m.unit_id) for m in vinculos))

    def token_redeems(user_id: UserId, link: str) -> bool:
        valor = link.rpartition("token=")[2]
        token = tokens.find_by_fingerprint(issuer.fingerprint(valor))
        return token is not None and token.user_id == IdentityUserId(user_id)

    def entregue_em_maos(user_id: UserId) -> bool:
        token = next(t for t in tokens.tokens.values() if t.user_id == IdentityUserId(user_id))
        return token.expires_at - token.issued_at == _TTL_EM_MAOS

    def email_ja_usado(email: str) -> None:
        nonlocal ocupantes
        ocupantes += 1
        users.add(
            User(
                id=IdentityUserId(f"ocupante-{ocupantes}"),
                email=Email(email),
                role=Role.EMPLOYEE,
                tenant_id=RestaurantId(tenant),
            ),
            hasher.unusable_hash(),
            (),
        )

    def unidade_inexistente() -> CenarioCru:
        return CenarioCru(
            argumento="unit_id", valor="unidade-fantasma", tipo_esperado=UnitNotFoundError
        )

    def envio_falha(eco_do_provedor: str) -> type[Exception]:
        sender.falhar_com(RuntimeError(eco_do_provedor))
        return InvitationNotSentError

    outros_papeis = 0

    def login_de_outro_papel(papel: str) -> UserId:
        nonlocal outros_papeis
        outros_papeis += 1
        role = Role.from_string(papel)
        user_id = f"outro-papel-{outros_papeis}"
        users.add(
            User(
                id=IdentityUserId(user_id),
                email=Email(f"{user_id}@contrato.exemplo"),
                role=role,
                # `platform_admin` não tem tenant; os outros exigem um (User).
                tenant_id=None if role is Role.PLATFORM_ADMIN else RestaurantId(tenant),
            ),
            hasher.unusable_hash(),
            (),
        )
        return UserId(user_id)

    def consulta_de_papel_falha(excecao: Exception) -> None:
        users.falhar_com = excecao

    contas = 0

    def _conta(
        email: str, role: Role, tenant_da_conta: str | None, unidades: tuple[str, ...]
    ) -> UserId:
        nonlocal contas
        contas += 1
        user_id = IdentityUserId(f"conta-{contas}")
        users.add(
            User(
                id=user_id,
                email=Email(email),
                role=role,
                tenant_id=None if tenant_da_conta is None else RestaurantId(tenant_da_conta),
            ),
            hasher.unusable_hash(),
            tuple(UnitMembership(user_id=user_id, unit_id=IdentityUnitId(u)) for u in unidades),
        )
        return UserId(user_id)

    def conta_existente(email: str, papel: str, unidades: tuple[str, ...]) -> UserId:
        role = Role.from_string(papel)
        return _conta(email, role, None if role is Role.PLATFORM_ADMIN else tenant, unidades)

    def conta_em_outro_tenant(email: str) -> UserId:
        return _conta(email, Role.MANAGER, "tenant-alheio", ("unidade-alheia",))

    def consulta_de_conta_falha(excecao: Exception) -> None:
        users.falhar_consulta_de_conta_com = excecao

    def unidade_de_outro_tenant() -> CenarioCru:
        restaurants.add(Restaurant(id=RestaurantId("tenant-alheio"), name="Alheia"))
        units.add(
            Unit(
                id=IdentityUnitId("unidade-alheia"),
                restaurant_id=RestaurantId("tenant-alheio"),
                name="Unidade Alheia",
            )
        )
        return CenarioCru(
            argumento="unit_id", valor="unidade-alheia", tipo_esperado=CrossTenantError
        )

    def tenant_inexistente() -> CenarioCru:
        return CenarioCru(
            argumento="tenant_id", valor="tenant-fantasma", tipo_esperado=RestaurantNotFoundError
        )

    return GatewaySobContrato(
        gateway=LocalIdentityGateway(fachada),
        tenant_id=tenant,
        unit_id=unidade,
        login_role_of=login_role_of,
        login_name_of=login_name_of,
        login_scope_of=login_scope_of,
        token_redeems=token_redeems,
        entregue_em_maos=entregue_em_maos,
        foi_revogado=lambda user_id: str(user_id) in sessoes.revogados,
        enviados_para=lambda email: [
            _link_do_corpo(m.body_text) for m in sender.enviadas if m.to == email
        ],
        email_ja_usado=email_ja_usado,
        # Os dois que o VO `Email` de identity recusa: o malformado pela regex e
        # o do byte NUL, que a regex aceitaria (Task 06 da 3.5, D8).
        emails_invalidos=lambda: ("nao-e-email", "nul\x00@dentro.com"),
        unidade_inexistente=unidade_inexistente,
        unidade_de_outro_tenant=unidade_de_outro_tenant,
        tenant_inexistente=tenant_inexistente,
        envio_falha=envio_falha,
        login_de_outro_papel=login_de_outro_papel,
        consulta_de_papel_falha=consulta_de_papel_falha,
        conta_existente=conta_existente,
        conta_em_outro_tenant=conta_em_outro_tenant,
        consulta_de_conta_falha=consulta_de_conta_falha,
    )


@pytest.fixture(params=IMPLEMENTACOES_DO_GATEWAY)
def gateway(request: pytest.FixtureRequest) -> GatewaySobContrato:
    """Parametriza a suíte de leis do gateway sobre as implementações do port.

    `"real"` é o `LocalIdentityGateway` sobre a fachada de identity, montada
    sobre os fakes de identity — sem banco: o contrato é sobre a **tradução**,
    não sobre a persistência. É aqui, e só aqui, que "e-mail já usado" significa
    "há um `User` com este e-mail" e "unidade de outro tenant" significa "há um
    `Restaurant` alheio com esta `Unit`" — o corpo do teste não sabe disso.
    """
    if request.param == "fake":
        return _gateway_fake()
    if request.param == "real":
        return _gateway_real()

    raise AssertionError(f"implementação desconhecida no contrato do gateway: {request.param!r}")


# ---------------------------------------------------------------------------
# Issue #194 — o contrato da consulta reversa (`EmployeeReferences`, `JobFunctionReferences`)
# ---------------------------------------------------------------------------
#
# Uma implementação por módulo que guarda o id, cada uma sobre a fachada e o repositório Postgres
# dela. Citar é arranjo, e cada lado o faz do seu jeito: por isso o holder leva `cite`.
EMPLOYEE_REFERENCES = ("fake", "scheduling", "timeclock")
JOB_FUNCTION_REFERENCES = ("fake", "scheduling")


@dataclass(frozen=True)
class EmployeeReferencesUnderContract:
    port: EmployeeReferences
    cite: Callable[[TenantId, UnitId, EmployeeId], None]


@dataclass(frozen=True)
class JobFunctionReferencesUnderContract:
    port: JobFunctionReferences
    cite: Callable[[TenantId, UnitId, JobFunctionId], None]


def _clean_engine(request: pytest.FixtureRequest) -> Engine:
    engine: Engine = request.getfixturevalue("engine")
    truncar_tudo(engine)
    return engine


@pytest.fixture(params=EMPLOYEE_REFERENCES)
def employee_references(request: pytest.FixtureRequest) -> EmployeeReferencesUnderContract:
    if request.param == "fake":
        fake = InMemoryRecordReferences()
        return EmployeeReferencesUnderContract(fake, fake.cite_employee)
    if request.param == "scheduling":
        schedules = PostgresScheduleRepository(_clean_engine(request))
        return EmployeeReferencesUnderContract(
            LocalScheduleReferences(ScheduleUsageFacade(schedules)),
            lambda tenant, unit, employee: schedule_demanding(
                schedules, tenant, unit, employee_id=employee
            ),
        )
    if request.param == "timeclock":
        links = PostgresClockPersonLinkRepository(_clean_engine(request))
        return EmployeeReferencesUnderContract(
            LocalClockLinkReferences(ClockLinkUsageFacade(links)),
            lambda tenant, unit, employee: link_to_the_clock(links, tenant, unit, employee),
        )
    raise AssertionError(f"implementação desconhecida em quem cita o registro: {request.param!r}")


@pytest.fixture(params=JOB_FUNCTION_REFERENCES)
def job_function_references(request: pytest.FixtureRequest) -> JobFunctionReferencesUnderContract:
    if request.param == "fake":
        fake = InMemoryRecordReferences()
        return JobFunctionReferencesUnderContract(
            fake, lambda tenant, _unit, job_function: fake.cite_job_function(tenant, job_function)
        )
    if request.param == "scheduling":
        schedules = PostgresScheduleRepository(_clean_engine(request))
        return JobFunctionReferencesUnderContract(
            LocalScheduleReferences(ScheduleUsageFacade(schedules)),
            lambda tenant, unit, job_function: schedule_demanding(
                schedules, tenant, unit, job_function_id=job_function
            ),
        )
    raise AssertionError(f"implementação desconhecida em quem cita a função: {request.param!r}")
