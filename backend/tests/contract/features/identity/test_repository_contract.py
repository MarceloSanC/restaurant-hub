"""Contrato dos quatro ports-out de identity — CA16.

**Cada teste deste arquivo roda duas vezes**: contra o fake in-memory e contra o
adapter PostgreSQL, com o **mesmo corpo**. É o que a Stage 2.2 encomendou à 2.3
para fechar o risco que ela registrou: "fake e futuro adapter Postgres divergirem
no contrato".

O valor está no que o teste **não** faz: não sabe qual implementação está usando,
não tem `if`, não tem variante. Um comportamento que difira entre as duas aparece
como o mesmo teste passando em `[fake]` e falhando em `[postgres]`.

Divergências que esta suíte já pegou (todas corrigidas na Stage 2.3, e todas
invisíveis para quem só rodasse os testes unitários da 2.2):

- os quatro fakes faziam upsert silencioso onde a PK do Postgres rejeita;
- o fake de usuário aceitava re-gravar o mesmo id, com um teste da 2.2 afirmando
  que isso era correto — contra o docstring do próprio port;
- vínculos repetidos eram acumulados pelo fake e rejeitados pela PK composta.

Fora do contrato, por decisão explícita (CA16): os ganchos que só existem no fake
e não pertencem ao port — `seed_membership`, `list_all_memberships`,
`leak_foreign_memberships` e os contadores `find_calls`. São instrumentação de
teste; exigi-los do adapter real seria inventar requisito.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from restaurant_hub.features.identity.application.dtos.identifiers import (
    PasswordHash,
    SessionId,
    SetupTokenId,
)
from restaurant_hub.features.identity.application.dtos.session import Session
from restaurant_hub.features.identity.application.dtos.setup_tokens import (
    PasswordSetupToken,
    SetupTokenPurpose,
)
from restaurant_hub.features.identity.application.errors import (
    EmailAlreadyRegisteredError,
    RestaurantAlreadyExistsError,
    SessionAlreadyExistsError,
    SessionFingerprintAlreadyExistsError,
    UnitAlreadyExistsError,
    UnitMembershipAlreadyExistsError,
    UnitNotFoundError,
    UserAlreadyExistsError,
    UserNotFoundError,
)
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.person_name import PersonName
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.features.identity.domain.value_objects.unit_membership import (
    UnitMembership,
)
from tests.contract.features.identity.conftest import Repositorios

pytestmark = pytest.mark.contract

_NOW = datetime(2026, 7, 19, 12, 0, tzinfo=UTC)
_TTL = timedelta(days=7)
_HASH = PasswordHash("hashed::s3nha")


def _semear_tenant(repos: Repositorios, tenant: str = "rest-a", unidade: str = "unit-a1") -> None:
    """Pré-requisitos de FK, criados pelos próprios ports.

    Semear pelos ports (e não por SQL) é o que mantém o corpo do teste idêntico
    para as duas implementações — o fake apenas guarda, o Postgres também satisfaz
    as chaves estrangeiras.
    """
    repos.restaurantes.add(Restaurant(id=RestaurantId(tenant), name="Cantina"))
    repos.unidades.add(Unit(id=UnitId(unidade), restaurant_id=RestaurantId(tenant), name="Centro"))


def _user(
    user_id: str = "user-1",
    email: str = "dono@x.com",
    tenant: str | None = "rest-a",
    role: Role = Role.OWNER,
) -> User:
    return User(
        id=UserId(user_id),
        email=Email(email),
        role=role,
        tenant_id=RestaurantId(tenant) if tenant is not None else None,
    )


def _unidade_a1(repos: Repositorios) -> Unit:
    unidade = repos.unidades.find_by_id(UnitId("unit-a1"))
    assert unidade is not None
    return unidade


def _session(
    session_id: str = "sess-1",
    user_id: str = "user-1",
    fingerprint: str = "fp::abc",
    *,
    expires_at: datetime | None = None,
    revoked_at: datetime | None = None,
) -> Session:
    return Session(
        id=SessionId(session_id),
        user_id=UserId(user_id),
        refresh_token_fingerprint=fingerprint,
        issued_at=_NOW,
        expires_at=expires_at if expires_at is not None else _NOW + _TTL,
        revoked_at=revoked_at,
    )


# ---------------------------------------------------------------------------
# RestaurantRepository
# ---------------------------------------------------------------------------


def test_restaurante_round_trip(repos: Repositorios) -> None:
    repos.restaurantes.add(Restaurant(id=RestaurantId("rest-a"), name="  Cantina  "))

    lido = repos.restaurantes.find_by_id(RestaurantId("rest-a"))

    assert lido is not None
    assert lido.id == "rest-a"
    # `name` verbatim nas duas implementações (ADR 2.3.0005).
    assert lido.name == "  Cantina  "


def test_restaurante_inexistente_devolve_none(repos: Repositorios) -> None:
    assert repos.restaurantes.find_by_id(RestaurantId("fantasma")) is None


def test_restaurante_duplicado_levanta(repos: Repositorios) -> None:
    """Divergência histórica: o fake sobrescrevia; o Postgres rejeitava."""
    repos.restaurantes.add(Restaurant(id=RestaurantId("rest-a"), name="Cantina"))

    with pytest.raises(RestaurantAlreadyExistsError):
        repos.restaurantes.add(Restaurant(id=RestaurantId("rest-a"), name="Outra"))

    # A recusa não grava nada: o fake valida antes de mutar, como a PK faz. É a
    # premissa da lei L3 do fake da unidade de trabalho (Stage 2.6, CA14).
    gravado = repos.restaurantes.find_by_id(RestaurantId("rest-a"))
    assert gravado is not None
    assert gravado.name == "Cantina"


# ---------------------------------------------------------------------------
# UnitRepository
# ---------------------------------------------------------------------------


def test_unidade_round_trip(repos: Repositorios) -> None:
    _semear_tenant(repos)

    lida = repos.unidades.find_by_id(UnitId("unit-a1"))

    assert lida is not None
    assert lida.id == "unit-a1"
    assert lida.restaurant_id == "rest-a"
    assert lida.name == "Centro"


def test_unidade_guarda_o_fuso_declarado(repos: Repositorios) -> None:
    """Issue #198 — o fuso não default volta como foi gravado, nos dois adapters."""
    repos.restaurantes.add(Restaurant(id=RestaurantId("rest-a"), name="Cantina"))
    repos.unidades.add(
        Unit(
            id=UnitId("unit-mao"),
            restaurant_id=RestaurantId("rest-a"),
            name="Manaus",
            timezone="America/Manaus",
        )
    )

    lida = repos.unidades.find_by_id(UnitId("unit-mao"))

    assert lida is not None
    assert lida.timezone == "America/Manaus"


def test_unidade_sem_fuso_declarado_volta_com_o_default(repos: Repositorios) -> None:
    _semear_tenant(repos)

    lida = repos.unidades.find_by_id(UnitId("unit-a1"))

    assert lida is not None
    assert lida.timezone == "America/Sao_Paulo"


def test_unidade_inexistente_devolve_none(repos: Repositorios) -> None:
    assert repos.unidades.find_by_id(UnitId("fantasma")) is None


def test_unidade_duplicada_levanta(repos: Repositorios) -> None:
    _semear_tenant(repos)

    with pytest.raises(UnitAlreadyExistsError):
        repos.unidades.add(
            Unit(id=UnitId("unit-a1"), restaurant_id=RestaurantId("rest-a"), name="Praia")
        )

    gravada = repos.unidades.find_by_id(UnitId("unit-a1"))
    assert gravada is not None
    assert gravada.name == "Centro"


def test_listagem_por_restaurante_traz_todas_as_dele_e_nenhuma_de_outro(
    repos: Repositorios,
) -> None:
    """Issue #258 (ADR 0.0.0026 §Decision 5) — o conjunto exato, sem ordem prometida.

    Duas unidades no tenant A e uma no B: um adapter que esquecesse o filtro
    devolveria três, e um que lesse só a primeira linha devolveria uma.
    """
    _semear_tenant(repos, tenant="rest-a", unidade="unit-a1")
    repos.unidades.add(
        Unit(
            id=UnitId("unit-a2"),
            restaurant_id=RestaurantId("rest-a"),
            name="Praia",
            timezone="America/Manaus",
        )
    )
    _semear_tenant(repos, tenant="rest-b", unidade="unit-b1")

    listadas = repos.unidades.list_by_restaurant(RestaurantId("rest-a"))

    assert isinstance(listadas, tuple)
    esperadas = {
        ("unit-a1", "rest-a", "Centro", "America/Sao_Paulo"),
        ("unit-a2", "rest-a", "Praia", "America/Manaus"),
    }
    assert {(u.id, u.restaurant_id, u.name, u.timezone) for u in listadas} == esperadas
    assert len(listadas) == len(esperadas)


def test_listagem_de_restaurante_sem_unidade_ou_inexistente_e_vazia(repos: Repositorios) -> None:
    repos.restaurantes.add(Restaurant(id=RestaurantId("rest-vazio"), name="Vazio"))
    _semear_tenant(repos)

    assert repos.unidades.list_by_restaurant(RestaurantId("rest-vazio")) == ()
    assert repos.unidades.list_by_restaurant(RestaurantId("fantasma")) == ()


def test_update_timezone_grava_o_fuso_e_so_ele(repos: Repositorios) -> None:
    """Issue #236 — a releitura traz o fuso novo; nome e restaurante, os gravados."""
    _semear_tenant(repos)
    # Nome divergente na entidade: o port grava só o fuso.
    repos.unidades.update_timezone(
        Unit(
            id=UnitId("unit-a1"),
            restaurant_id=RestaurantId("rest-a"),
            name="Outro nome",
            timezone="America/Manaus",
        )
    )

    lida = _unidade_a1(repos)
    assert (lida.restaurant_id, lida.name, lida.timezone) == ("rest-a", "Centro", "America/Manaus")


def test_update_timezone_atinge_so_a_unidade_indicada(repos: Repositorios) -> None:
    _semear_tenant(repos, tenant="rest-a", unidade="unit-a1")
    repos.unidades.add(
        Unit(id=UnitId("unit-a2"), restaurant_id=RestaurantId("rest-a"), name="Praia")
    )

    repos.unidades.update_timezone(
        Unit(
            id=UnitId("unit-a1"),
            restaurant_id=RestaurantId("rest-a"),
            name="Centro",
            timezone="UTC",
        )
    )

    vizinha = repos.unidades.find_by_id(UnitId("unit-a2"))
    assert vizinha is not None
    assert vizinha.timezone == "America/Sao_Paulo"


def test_update_timezone_de_unidade_inexistente_levanta_e_nao_cria_linha(
    repos: Repositorios,
) -> None:
    repos.restaurantes.add(Restaurant(id=RestaurantId("rest-a"), name="Cantina"))
    fantasma = Unit(
        id=UnitId("fantasma"), restaurant_id=RestaurantId("rest-a"), name="X", timezone="UTC"
    )

    with pytest.raises(UnitNotFoundError) as erro:
        repos.unidades.update_timezone(fantasma)

    assert erro.value.unit_id == "fantasma"
    assert repos.unidades.find_by_id(UnitId("fantasma")) is None


def test_update_timezone_nao_atravessa_tenant(repos: Repositorios) -> None:
    """A unidade existe, mas sob outro restaurante: a escrita recusa e nada muda."""
    _semear_tenant(repos, tenant="rest-a", unidade="unit-a1")
    repos.restaurantes.add(Restaurant(id=RestaurantId("rest-b"), name="Outra"))

    with pytest.raises(UnitNotFoundError):
        repos.unidades.update_timezone(
            Unit(
                id=UnitId("unit-a1"),
                restaurant_id=RestaurantId("rest-b"),
                name="Centro",
                timezone="UTC",
            )
        )

    lida = _unidade_a1(repos)
    assert (lida.restaurant_id, lida.timezone) == ("rest-a", "America/Sao_Paulo")


def test_update_name_grava_o_nome_e_so_ele(repos: Repositorios) -> None:
    """Issue #451 — o fuso divergente da entidade não é gravado, e a vizinha não muda."""
    _semear_tenant(repos)
    repos.unidades.add(
        Unit(id=UnitId("unit-a2"), restaurant_id=RestaurantId("rest-a"), name="Praia")
    )
    repos.unidades.update_name(
        Unit(
            id=UnitId("unit-a1"),
            restaurant_id=RestaurantId("rest-a"),
            name="Centro novo",
            timezone="America/Manaus",
        )
    )

    lida = _unidade_a1(repos)
    assert (lida.restaurant_id, lida.name, lida.timezone) == (
        "rest-a",
        "Centro novo",
        "America/Sao_Paulo",
    )
    vizinha = repos.unidades.find_by_id(UnitId("unit-a2"))
    assert vizinha is not None
    assert vizinha.name == "Praia"


@pytest.mark.parametrize(("restaurante", "unidade"), [("rest-b", "unit-a1"), ("rest-a", "nenhuma")])
def test_update_name_de_unidade_de_outro_restaurante_ou_ausente_levanta_e_nada_muda(
    repos: Repositorios, restaurante: str, unidade: str
) -> None:
    _semear_tenant(repos, tenant="rest-a", unidade="unit-a1")
    repos.restaurantes.add(Restaurant(id=RestaurantId("rest-b"), name="Outra"))

    with pytest.raises(UnitNotFoundError):
        repos.unidades.update_name(
            Unit(id=UnitId(unidade), restaurant_id=RestaurantId(restaurante), name="Invasora")
        )

    assert _unidade_a1(repos).name == "Centro"
    assert repos.unidades.find_by_id(UnitId("nenhuma")) is None


# ---------------------------------------------------------------------------
# UserRepository
# ---------------------------------------------------------------------------


def test_usuario_round_trip(repos: Repositorios) -> None:
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)

    lido = repos.usuarios.find_by_id(UserId("user-1"))

    assert lido is not None
    assert lido.id == "user-1"
    assert lido.email == Email("dono@x.com")
    assert lido.role is Role.OWNER
    assert lido.tenant_id == "rest-a"


def test_usuario_inexistente_devolve_none(repos: Repositorios) -> None:
    assert repos.usuarios.find_by_id(UserId("fantasma")) is None


def test_platform_admin_round_trip_sem_tenant(repos: Repositorios) -> None:
    repos.usuarios.add(_user("adm", "adm@x.com", tenant=None, role=Role.PLATFORM_ADMIN), _HASH)

    lido = repos.usuarios.find_by_id(UserId("adm"))
    assert lido is not None
    assert lido.tenant_id is None


def test_usuario_com_id_duplicado_levanta_erro_de_id(repos: Repositorios) -> None:
    """**A divergência principal que esta Stage foi encomendada para fechar.**

    O fake aceitava re-gravar o mesmo `user_id` (com um teste da 2.2 afirmando que
    era correto), enquanto a PK do Postgres rejeita. O erro é o de **id**, não o de
    e-mail: o e-mail é do próprio usuário.
    """
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)
    dono = _user()

    with pytest.raises(UserAlreadyExistsError):
        repos.usuarios.add(
            dono, PasswordHash("hashed::outra"), [dono.link_to_unit(_unidade_a1(repos))]
        )

    # Nem a credencial nem o vínculo da tentativa recusada ficam gravados.
    credenciais = repos.usuarios.find_credentials_by_email(Email("dono@x.com"))
    assert credenciais is not None
    assert credenciais.password_hash == _HASH
    assert repos.usuarios.list_memberships(UserId("user-1")) == ()


def test_email_duplicado_em_outro_tenant_levanta(repos: Repositorios) -> None:
    """Unicidade GLOBAL — um índice por `(tenant_id, email)` passaria batido."""
    _semear_tenant(repos)
    _semear_tenant(repos, tenant="rest-b", unidade="unit-b1")
    repos.usuarios.add(_user("user-1", "dono@x.com", tenant="rest-a"), _HASH)

    segundo = _user("user-2", "dono@x.com", tenant="rest-b")
    unidade_b1 = repos.unidades.find_by_id(UnitId("unit-b1"))
    assert unidade_b1 is not None

    with pytest.raises(EmailAlreadyRegisteredError):
        repos.usuarios.add(segundo, _HASH, [segundo.link_to_unit(unidade_b1)])

    assert repos.usuarios.find_by_id(UserId("user-2")) is None
    assert repos.usuarios.list_memberships(UserId("user-2")) == ()
    credenciais = repos.usuarios.find_credentials_by_email(Email("dono@x.com"))
    assert credenciais is not None
    assert credenciais.user.id == "user-1"


def test_vinculo_repetido_no_mesmo_add_levanta_e_nao_grava_o_usuario(
    repos: Repositorios,
) -> None:
    """PK composta `(user_id, unit_id)`: o `add` inteiro é recusado, não só o vínculo."""
    _semear_tenant(repos)
    dono = _user()
    vinculo = dono.link_to_unit(_unidade_a1(repos))

    with pytest.raises(UnitMembershipAlreadyExistsError):
        repos.usuarios.add(dono, _HASH, [vinculo, vinculo])

    assert repos.usuarios.find_by_id(UserId("user-1")) is None
    assert repos.usuarios.list_memberships(UserId("user-1")) == ()


def test_exists_by_email_e_global_e_ignora_caixa(repos: Repositorios) -> None:
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)

    assert repos.usuarios.exists_by_email(Email("dono@x.com")) is True
    assert repos.usuarios.exists_by_email(Email("DONO@X.COM")) is True
    assert repos.usuarios.exists_by_email(Email("ninguem@x.com")) is False


def test_find_credentials_devolve_usuario_e_hash(repos: Repositorios) -> None:
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)

    credencial = repos.usuarios.find_credentials_by_email(Email("dono@x.com"))

    assert credencial is not None
    assert credencial.user.id == "user-1"
    assert credencial.password_hash == _HASH


def test_find_credentials_de_email_inexistente_devolve_none(repos: Repositorios) -> None:
    assert repos.usuarios.find_credentials_by_email(Email("ninguem@x.com")) is None


def test_vinculos_sao_gravados_com_o_usuario(repos: Repositorios) -> None:
    """Comparação como **conjunto**: ordem não faz parte do contrato.

    O fake devolve em ordem de inserção; SQL sem `ORDER BY` não garante ordem
    nenhuma. Asserir sequência aqui produziria um teste que passa por acidente e
    fica intermitente quando o plano de query mudar.
    """
    _semear_tenant(repos)
    repos.unidades.add(
        Unit(id=UnitId("unit-a2"), restaurant_id=RestaurantId("rest-a"), name="Praia")
    )
    user = _user()
    vinculos = [
        UnitMembership(user_id=user.id, unit_id=UnitId("unit-a1")),
        UnitMembership(user_id=user.id, unit_id=UnitId("unit-a2")),
    ]

    repos.usuarios.add(user, _HASH, vinculos)

    assert set(repos.usuarios.list_memberships(user.id)) == set(vinculos)


def test_usuario_sem_vinculo_devolve_tupla_vazia(repos: Repositorios) -> None:
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)

    assert repos.usuarios.list_memberships(UserId("user-1")) == ()


# ---------------------------------------------------------------------------
# SessionRepository
# ---------------------------------------------------------------------------


def test_sessao_round_trip_em_utc(repos: Repositorios) -> None:
    """O fuso precisa sobreviver nas duas implementações.

    O fake guarda o objeto e devolve exatamente o que recebeu; o Postgres passa por
    `timestamptz` e volta no fuso da sessão, normalizado pelo mapper. Sem a
    normalização, este teste passaria em `[fake]` e falharia em `[postgres]` fora
    de UTC — que é precisamente o tipo de divergência que a suíte existe para pegar.
    """
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)
    sessao = _session()

    repos.sessoes.add(sessao)
    lida = repos.sessoes.find_by_fingerprint("fp::abc")

    assert lida is not None
    assert lida.issued_at == sessao.issued_at
    assert lida.expires_at == sessao.expires_at
    assert lida.issued_at.tzinfo is not None
    assert lida.expires_at.utcoffset() == timedelta(0)


def test_find_by_fingerprint_nao_filtra_revogada(repos: Repositorios) -> None:
    """Regra 1 do port: filtrar tornaria reuso de token indetectável na 2.4."""
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)
    repos.sessoes.add(_session())

    repos.sessoes.revoke(SessionId("sess-1"), _NOW)

    lida = repos.sessoes.find_by_fingerprint("fp::abc")
    assert lida is not None
    assert lida.revoked_at is not None


def test_find_by_fingerprint_nao_filtra_expirada(repos: Repositorios) -> None:
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)
    repos.sessoes.add(_session(expires_at=_NOW - timedelta(seconds=1)))

    lida = repos.sessoes.find_by_fingerprint("fp::abc")
    assert lida is not None
    assert lida.is_active(_NOW) is False


def test_find_by_fingerprint_inexistente_devolve_none(repos: Repositorios) -> None:
    assert repos.sessoes.find_by_fingerprint("fp::nada") is None


def test_revogar_duas_vezes_preserva_o_primeiro_instante(repos: Repositorios) -> None:
    """Regra 2 — idempotência forte, nas duas implementações."""
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)
    repos.sessoes.add(_session())
    primeira = _NOW
    segunda = _NOW + timedelta(hours=1)

    # O booleano é o que a rotação usa para saber se perdeu a corrida (ADR 2.6.0002 §1b).
    assert repos.sessoes.revoke(SessionId("sess-1"), primeira) is True
    assert repos.sessoes.revoke(SessionId("sess-1"), segunda) is False

    lida = repos.sessoes.find_by_fingerprint("fp::abc")
    assert lida is not None
    assert lida.revoked_at == primeira


def test_revogar_id_inexistente_nao_levanta(repos: Repositorios) -> None:
    """Regra 3 — no-op silencioso, e quem chama fica sabendo que nada revogou."""
    assert repos.sessoes.revoke(SessionId("fantasma"), _NOW) is False


def test_revoke_all_atinge_so_o_usuario_indicado(repos: Repositorios) -> None:
    _semear_tenant(repos)
    repos.usuarios.add(_user("user-1", "a@x.com"), _HASH)
    repos.usuarios.add(_user("user-2", "b@x.com"), _HASH)
    repos.sessoes.add(_session("sess-1", "user-1", "fp::a"))
    repos.sessoes.add(_session("sess-2", "user-2", "fp::b"))

    repos.sessoes.revoke_all_for_user(UserId("user-1"), _NOW)

    do_um = repos.sessoes.find_by_fingerprint("fp::a")
    do_dois = repos.sessoes.find_by_fingerprint("fp::b")
    assert do_um is not None and do_um.revoked_at == _NOW
    assert do_dois is not None and do_dois.revoked_at is None


def test_sessao_com_id_duplicado_levanta(repos: Repositorios) -> None:
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)
    repos.sessoes.add(_session("sess-1", fingerprint="fp::a"))

    with pytest.raises(SessionAlreadyExistsError):
        repos.sessoes.add(_session("sess-1", fingerprint="fp::b"))

    assert repos.sessoes.find_by_fingerprint("fp::b") is None
    original = repos.sessoes.find_by_fingerprint("fp::a")
    assert original is not None
    assert original.id == "sess-1"


def test_fingerprint_duplicado_levanta_erro_proprio(repos: Repositorios) -> None:
    """Erro distinto do de id: fingerprint repetido é sinal de reuso de token."""
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)
    repos.sessoes.add(_session("sess-1", fingerprint="fp::a"))

    with pytest.raises(SessionFingerprintAlreadyExistsError):
        repos.sessoes.add(_session("sess-2", fingerprint="fp::a"))

    original = repos.sessoes.find_by_fingerprint("fp::a")
    assert original is not None
    assert original.id == "sess-1"
    # Contagem pelo próprio port: um fake que gravasse `sess-2` antes de checar o
    # fingerprint teria duas linhas com `fp::a` e o `find` acima ainda acharia a
    # primeira. O expurgo de tudo devolve quantas linhas existiam.
    assert repos.sessoes.purge_expired(_NOW + _TTL + timedelta(days=1)) == 1


def test_purge_expired_usa_fronteira_inclusiva(repos: Repositorios) -> None:
    """`expires_at == before` já expirou — a mesma fronteira de `is_active`."""
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)
    repos.sessoes.add(_session("sess-borda", fingerprint="fp::borda", expires_at=_NOW))

    assert repos.sessoes.purge_expired(_NOW) == 1
    assert repos.sessoes.find_by_fingerprint("fp::borda") is None


def test_purge_expired_preserva_validas_e_conta_o_removido(repos: Repositorios) -> None:
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)
    repos.sessoes.add(_session("viva", fingerprint="fp::viva", expires_at=_NOW + _TTL))
    repos.sessoes.add(_session("morta", fingerprint="fp::morta", expires_at=_NOW - _TTL))

    assert repos.sessoes.purge_expired(_NOW) == 1
    assert repos.sessoes.find_by_fingerprint("fp::viva") is not None
    assert repos.sessoes.find_by_fingerprint("fp::morta") is None


def test_purge_expired_poupa_revogada_ainda_nao_expirada(repos: Repositorios) -> None:
    """Expurgo é por expiração, não por revogação — preserva a forense."""
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)
    repos.sessoes.add(_session(expires_at=_NOW + _TTL))
    repos.sessoes.revoke(SessionId("sess-1"), _NOW)

    assert repos.sessoes.purge_expired(_NOW) == 0
    assert repos.sessoes.find_by_fingerprint("fp::abc") is not None


def test_purge_expired_em_repositorio_vazio_devolve_zero(repos: Repositorios) -> None:
    assert repos.sessoes.purge_expired(_NOW) == 0


# ---------------------------------------------------------------------------
# PasswordSetupTokenRepository e set_password_hash — Stage 2.5
#
# Estas duas baterias existiam separadas (uma só para o fake, outra só para o
# Postgres), escritas à mão com corpos diferentes. A auditoria de testes apontou
# o buraco: duas baterias independentes provam que cada implementação faz o que o
# seu próprio teste diz, e **não** que fazem a mesma coisa — que é exatamente o
# risco que o concept §10 registrou para o `consume` condicional.
# ---------------------------------------------------------------------------


# `noqa: PLR0913` — fábrica de fixture: cada parâmetro é uma coluna do registro.
def _setup_token(  # noqa: PLR0913
    token_id: str = "tok-1",
    *,
    user_id: str = "user-1",
    purpose: SetupTokenPurpose = SetupTokenPurpose.INVITATION,
    fingerprint: str = "sfp::abc",
    expires_at: datetime | None = None,
    consumed_at: datetime | None = None,
) -> PasswordSetupToken:
    return PasswordSetupToken(
        id=SetupTokenId(token_id),
        user_id=UserId(user_id),
        purpose=purpose,
        token_fingerprint=fingerprint,
        issued_at=_NOW,
        expires_at=expires_at if expires_at is not None else _NOW + _TTL,
        consumed_at=consumed_at,
    )


def _com_usuario(repos: Repositorios) -> None:
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)


def test_setup_token_faz_round_trip(repos: Repositorios) -> None:
    _com_usuario(repos)
    repos.tokens_de_setup.add(_setup_token())

    lido = repos.tokens_de_setup.find_by_fingerprint("sfp::abc")

    assert lido is not None
    assert lido.id == "tok-1"
    assert lido.user_id == "user-1"
    assert lido.purpose is SetupTokenPurpose.INVITATION
    assert lido.consumed_at is None


def test_find_by_fingerprint_de_setup_nao_filtra_consumido(repos: Repositorios) -> None:
    """Filtrar tornaria um replay indistinguível de um token forjado."""
    _com_usuario(repos)
    repos.tokens_de_setup.add(_setup_token(consumed_at=_NOW))

    assert repos.tokens_de_setup.find_by_fingerprint("sfp::abc") is not None


def test_find_by_fingerprint_de_setup_nao_filtra_expirado(repos: Repositorios) -> None:
    _com_usuario(repos)
    repos.tokens_de_setup.add(_setup_token(expires_at=_NOW - timedelta(days=1)))

    assert repos.tokens_de_setup.find_by_fingerprint("sfp::abc") is not None


def test_find_by_fingerprint_de_setup_desconhecido_e_none(repos: Repositorios) -> None:
    assert repos.tokens_de_setup.find_by_fingerprint("sfp::nao-existe") is None


def test_consume_de_setup_devolve_true_e_depois_false(repos: Repositorios) -> None:
    """O booleano **é** o contrato de uso único — a mesma semântica nas duas."""
    _com_usuario(repos)
    repos.tokens_de_setup.add(_setup_token())

    primeiro = repos.tokens_de_setup.consume(SetupTokenId("tok-1"), _NOW)
    segundo = repos.tokens_de_setup.consume(SetupTokenId("tok-1"), _NOW + _TTL)

    assert primeiro is True
    assert segundo is False


def test_consume_de_setup_preserva_o_instante_do_primeiro_uso(repos: Repositorios) -> None:
    _com_usuario(repos)
    repos.tokens_de_setup.add(_setup_token())
    repos.tokens_de_setup.consume(SetupTokenId("tok-1"), _NOW)
    repos.tokens_de_setup.consume(SetupTokenId("tok-1"), _NOW + _TTL)

    lido = repos.tokens_de_setup.find_by_fingerprint("sfp::abc")
    assert lido is not None
    assert lido.consumed_at == _NOW


def test_consume_de_setup_inexistente_devolve_false(repos: Repositorios) -> None:
    """`False`, não exceção: quem consome já trata `False` como token inválido."""
    assert repos.tokens_de_setup.consume(SetupTokenId("nao-existe"), _NOW) is False


def test_invalidate_com_proposito_preserva_o_outro(repos: Repositorios) -> None:
    _com_usuario(repos)
    repos.tokens_de_setup.add(
        _setup_token("convite", purpose=SetupTokenPurpose.INVITATION, fingerprint="sfp::c")
    )
    repos.tokens_de_setup.add(
        _setup_token("reset", purpose=SetupTokenPurpose.PASSWORD_RESET, fingerprint="sfp::r")
    )

    invalidados = repos.tokens_de_setup.invalidate_all_for_user(
        UserId("user-1"), _NOW, purpose=SetupTokenPurpose.PASSWORD_RESET
    )

    assert invalidados == 1
    convite = repos.tokens_de_setup.find_by_fingerprint("sfp::c")
    assert convite is not None
    assert convite.consumed_at is None


def test_invalidate_sem_proposito_atinge_todos(repos: Repositorios) -> None:
    _com_usuario(repos)
    repos.tokens_de_setup.add(
        _setup_token("convite", purpose=SetupTokenPurpose.INVITATION, fingerprint="sfp::c")
    )
    repos.tokens_de_setup.add(
        _setup_token("reset", purpose=SetupTokenPurpose.PASSWORD_RESET, fingerprint="sfp::r")
    )

    esperado = 2
    assert repos.tokens_de_setup.invalidate_all_for_user(UserId("user-1"), _NOW) == esperado


def test_invalidate_alcanca_expirado_nao_consumido(repos: Repositorios) -> None:
    """Regra 4 do port: o predicado é `consumed_at IS NULL`, sem termo de expiração.

    É o caso exato em que fake e adapter divergiriam em silêncio, e a contagem é
    observável — a CA13 assere sobre ela.
    """
    _com_usuario(repos)
    repos.tokens_de_setup.add(_setup_token(expires_at=_NOW - timedelta(days=1)))

    assert repos.tokens_de_setup.invalidate_all_for_user(UserId("user-1"), _NOW) == 1


def test_invalidate_nao_reescreve_consumo_gravado(repos: Repositorios) -> None:
    _com_usuario(repos)
    repos.tokens_de_setup.add(_setup_token(consumed_at=_NOW))

    assert repos.tokens_de_setup.invalidate_all_for_user(UserId("user-1"), _NOW + _TTL) == 0

    lido = repos.tokens_de_setup.find_by_fingerprint("sfp::abc")
    assert lido is not None
    assert lido.consumed_at == _NOW


def test_purge_de_setup_token_e_inclusivo_na_fronteira(repos: Repositorios) -> None:
    """`is_usable` é half-open, então em `expires_at == before` já expirou."""
    _com_usuario(repos)
    repos.tokens_de_setup.add(
        _setup_token(expires_at=_NOW, purpose=SetupTokenPurpose.PASSWORD_RESET)
    )

    assert repos.tokens_de_setup.purge_expired(_NOW) == 1
    assert repos.tokens_de_setup.find_by_fingerprint("sfp::abc") is None


def test_purge_preserva_o_convite_em_aberto_e_leva_o_consumido(repos: Repositorios) -> None:
    """Issue #328 — o convite vencido e não consumido é o que marca a conta pendente."""
    _com_usuario(repos)
    repos.tokens_de_setup.add(_setup_token("aberto", fingerprint="sfp::a", expires_at=_NOW))
    repos.tokens_de_setup.add(
        _setup_token("usado", fingerprint="sfp::b", expires_at=_NOW, consumed_at=_NOW)
    )

    assert repos.tokens_de_setup.purge_expired(_NOW) == 1
    assert repos.tokens_de_setup.find_by_fingerprint("sfp::a") is not None
    assert repos.tokens_de_setup.find_by_fingerprint("sfp::b") is None


def test_contas_com_convite_em_aberto(repos: Repositorios) -> None:
    """Issue #328 — só convite, só não consumido (mesmo vencido), só entre as pedidas."""
    _semear_tenant(repos)
    for n in ("aberto", "vencido", "consumido", "reset", "sem-token", "nao-pedida"):
        repos.usuarios.add(_user(n, f"{n}@x.com"), _HASH)
    antes = _NOW - timedelta(days=1)
    for token in (
        _setup_token("t1", user_id="aberto", fingerprint="f1"),
        _setup_token("t2", user_id="vencido", fingerprint="f2", expires_at=antes),
        _setup_token("t3", user_id="consumido", fingerprint="f3", consumed_at=_NOW),
        _setup_token(
            "t4", user_id="reset", fingerprint="f4", purpose=SetupTokenPurpose.PASSWORD_RESET
        ),
        _setup_token("t5", user_id="nao-pedida", fingerprint="f5"),
    ):
        repos.tokens_de_setup.add(token)
    pedidas = [UserId(n) for n in ("aberto", "vencido", "consumido", "reset", "sem-token")]

    assert repos.tokens_de_setup.list_users_with_open_invitation(pedidas) == {"aberto", "vencido"}
    assert repos.tokens_de_setup.list_users_with_open_invitation([]) == frozenset()


def _dois_tenants_com_vinculos(repos: Repositorios) -> None:
    _semear_tenant(repos)
    _semear_tenant(repos, "rest-b", "unit-b1")
    repos.unidades.add(Unit(id=UnitId("unit-a2"), restaurant_id=RestaurantId("rest-a"), name="P"))
    unidades = {u: repos.unidades.find_by_id(UnitId(u)) for u in ("unit-a1", "unit-a2", "unit-b1")}
    for user_id, tenant, vinculos in (
        ("dono-a", "rest-a", ()),
        ("ger-a", "rest-a", ("unit-a1",)),
        ("ger-b", "rest-b", ("unit-b1",)),
    ):
        user = _user(user_id, f"{user_id}@x.com", tenant, Role.MANAGER)
        links = [user.link_to_unit(u) for n in vinculos if (u := unidades[n]) is not None]
        repos.usuarios.add(user, _HASH, links)
    repos.usuarios.add(_user("adm", "adm@x.com", None, Role.PLATFORM_ADMIN), _HASH)


def test_contas_e_vinculos_do_tenant_nao_trazem_os_de_outro(repos: Repositorios) -> None:
    """Issue #328 — o filtro de tenant é do repositório, nos dois métodos."""
    _dois_tenants_com_vinculos(repos)

    contas = repos.usuarios.list_by_tenant(RestaurantId("rest-a"))
    vinculos = repos.usuarios.list_memberships_by_tenant(RestaurantId("rest-a"))

    assert {(c.id, c.email.value, c.role, c.tenant_id) for c in contas} == {
        ("dono-a", "dono-a@x.com", Role.MANAGER, "rest-a"),
        ("ger-a", "ger-a@x.com", Role.MANAGER, "rest-a"),
    }
    assert {(v.user_id, v.unit_id) for v in vinculos} == {("ger-a", "unit-a1")}
    assert repos.usuarios.list_by_tenant(RestaurantId("nao-existe")) == ()


def test_update_access_troca_papel_e_vinculos_e_so_da_conta(repos: Repositorios) -> None:
    """Issue #328 — a lista substitui a anterior; hash, e-mail e as outras contas ficam."""
    _dois_tenants_com_vinculos(repos)
    praia = repos.unidades.find_by_id(UnitId("unit-a2"))
    gerente = repos.usuarios.find_by_id(UserId("ger-a"))
    assert praia is not None
    assert gerente is not None
    novo = gerente.change_role(Role.HR)

    repos.usuarios.update_access(novo, [novo.link_to_unit(praia)])

    lido = repos.usuarios.find_by_id(UserId("ger-a"))
    credenciais = repos.usuarios.find_credentials_by_email(Email("ger-a@x.com"))
    assert lido is not None
    assert credenciais is not None
    assert (lido.role, lido.email.value) == (Role.HR, "ger-a@x.com")
    assert credenciais.password_hash == _HASH
    assert [m.unit_id for m in repos.usuarios.list_memberships(UserId("ger-a"))] == ["unit-a2"]
    assert len(repos.usuarios.list_memberships(UserId("ger-b"))) == 1

    repos.usuarios.update_access(novo, [])
    assert repos.usuarios.list_memberships(UserId("ger-a")) == ()


def test_update_access_de_conta_fora_do_tenant_nao_grava_nada(repos: Repositorios) -> None:
    """Issue #328 — o tenant está no `WHERE`: a conta de outro restaurante não é tocada."""
    _dois_tenants_com_vinculos(repos)
    for impostor in (
        _user("ger-b", "ger-b@x.com", "rest-a", Role.OWNER),
        _user("fantasma", "fantasma@x.com", "rest-a", Role.OWNER),
    ):
        with pytest.raises(UserNotFoundError):
            repos.usuarios.update_access(impostor, [])

    intacto = repos.usuarios.find_by_id(UserId("ger-b"))
    assert intacto is not None
    assert intacto.role is Role.MANAGER
    assert len(repos.usuarios.list_memberships(UserId("ger-b"))) == 1


def test_update_active_muda_so_a_situacao_e_toda_leitura_a_traz(repos: Repositorios) -> None:
    """Issue #259 — papel, hash, vínculos e as outras contas ficam, na ida e na volta."""
    _dois_tenants_com_vinculos(repos)
    gerente = repos.usuarios.find_by_id(UserId("ger-a"))
    assert gerente is not None
    assert gerente.is_active

    # O papel divergente prova que só a situação é gravada.
    for conta in (gerente.change_role(Role.OWNER).deactivate(), gerente.reactivate()):
        repos.usuarios.update_active(conta)

        lido = repos.usuarios.find_by_id(UserId("ger-a"))
        credenciais = repos.usuarios.find_credentials_by_email(Email("ger-a@x.com"))
        do_tenant = repos.usuarios.list_by_tenant(RestaurantId("rest-a"))
        assert lido is not None
        assert credenciais is not None
        assert lido.is_active is credenciais.user.is_active is conta.is_active
        assert {c.id: c.is_active for c in do_tenant} == {
            "dono-a": True,
            "ger-a": conta.is_active,
        }
        assert (lido.role, credenciais.password_hash) == (Role.MANAGER, _HASH)
        assert len(repos.usuarios.list_memberships(UserId("ger-a"))) == 1


def test_conta_criada_desativada_e_lida_desativada(repos: Repositorios) -> None:
    _semear_tenant(repos)
    repos.usuarios.add(_user("user-1", "ana@x.com").deactivate(), _HASH)

    lido = repos.usuarios.find_by_id(UserId("user-1"))
    assert lido is not None
    assert not lido.is_active


def test_update_active_de_conta_fora_do_tenant_nao_grava_nada(repos: Repositorios) -> None:
    """Issue #259 — o tenant está no `WHERE`, como em `update_access`."""
    _dois_tenants_com_vinculos(repos)
    for impostor in (
        _user("ger-b", "ger-b@x.com", "rest-a", Role.MANAGER),
        _user("fantasma", "fantasma@x.com", "rest-a", Role.MANAGER),
    ):
        with pytest.raises(UserNotFoundError):
            repos.usuarios.update_active(impostor.deactivate())

    intacto = repos.usuarios.find_by_id(UserId("ger-b"))
    assert intacto is not None
    assert intacto.is_active


def test_update_email_muda_so_o_email_e_libera_o_antigo(repos: Repositorios) -> None:
    """Issue #451 — papel, situação, hash e vínculos ficam; o antigo fica livre."""
    _dois_tenants_com_vinculos(repos)
    gerente = repos.usuarios.find_by_id(UserId("ger-a"))
    assert gerente is not None

    # Papel e situação divergentes provam que só o e-mail é gravado.
    divergente = gerente.change_role(Role.OWNER).deactivate()
    repos.usuarios.update_email(divergente.change_email(Email("certo@x.com")))

    credenciais = repos.usuarios.find_credentials_by_email(Email("certo@x.com"))
    assert credenciais is not None
    lido = credenciais.user
    assert (lido.id, lido.role, lido.is_active) == ("ger-a", Role.MANAGER, True)
    assert credenciais.password_hash == _HASH
    assert len(repos.usuarios.list_memberships(UserId("ger-a"))) == 1
    assert not repos.usuarios.exists_by_email(Email("ger-a@x.com"))


def test_update_email_recusa_o_de_outra_conta_e_aceita_o_proprio(repos: Repositorios) -> None:
    """Issue #451 — a unicidade é global; o e-mail que a conta já tem não é conflito."""
    _dois_tenants_com_vinculos(repos)
    gerente = repos.usuarios.find_by_id(UserId("ger-a"))
    assert gerente is not None

    with pytest.raises(EmailAlreadyRegisteredError, match=r"ger-b@x\.com"):
        repos.usuarios.update_email(gerente.change_email(Email("ger-b@x.com")))
    repos.usuarios.update_email(gerente)

    lido = repos.usuarios.find_by_id(UserId("ger-a"))
    assert lido is not None
    assert lido.email.value == "ger-a@x.com"


def test_update_email_de_conta_fora_do_tenant_nao_grava_nada(repos: Repositorios) -> None:
    _dois_tenants_com_vinculos(repos)
    impostor = _user("ger-b", "tomado@x.com", "rest-a", Role.MANAGER)

    with pytest.raises(UserNotFoundError):
        repos.usuarios.update_email(impostor)

    assert not repos.usuarios.exists_by_email(Email("tomado@x.com"))
    assert repos.usuarios.exists_by_email(Email("ger-b@x.com"))


def test_purge_de_setup_token_preserva_valido(repos: Repositorios) -> None:
    _com_usuario(repos)
    repos.tokens_de_setup.add(_setup_token(expires_at=_NOW + timedelta(seconds=1)))

    assert repos.tokens_de_setup.purge_expired(_NOW) == 0


def test_set_password_hash_troca_o_hash(repos: Repositorios) -> None:
    _com_usuario(repos)
    novo = PasswordHash("hashed::nova")

    repos.usuarios.set_password_hash(UserId("user-1"), novo)

    credenciais = repos.usuarios.find_credentials_by_email(Email("dono@x.com"))
    assert credenciais is not None
    assert credenciais.password_hash == novo


def test_set_password_hash_nao_altera_identidade(repos: Repositorios) -> None:
    """Redefinir a senha não redefine quem a pessoa é."""
    _com_usuario(repos)

    repos.usuarios.set_password_hash(UserId("user-1"), PasswordHash("hashed::outra"))

    lido = repos.usuarios.find_by_id(UserId("user-1"))
    assert lido is not None
    assert lido.email == Email("dono@x.com")
    assert lido.role is Role.OWNER


def test_set_name_muda_so_o_nome_e_toda_leitura_o_traz(repos: Repositorios) -> None:
    """Issue #437 — com nome e de volta a sem nome, e as outras contas ficam."""
    _dois_tenants_com_vinculos(repos)

    for nome in (PersonName("Zé Ø"), None):
        repos.usuarios.set_name(UserId("ger-a"), nome)

        lido = repos.usuarios.find_by_id(UserId("ger-a"))
        credenciais = repos.usuarios.find_credentials_by_email(Email("ger-a@x.com"))
        do_tenant = repos.usuarios.list_by_tenant(RestaurantId("rest-a"))
        assert lido is not None
        assert credenciais is not None
        assert lido.name == credenciais.user.name == nome
        assert {c.id: c.name for c in do_tenant} == {"dono-a": None, "ger-a": nome}
        assert (lido.role, lido.is_active) == (Role.MANAGER, True)
        assert credenciais.password_hash == _HASH


def test_a_conta_criada_com_nome_e_lida_com_nome_e_a_edicao_o_guarda(repos: Repositorios) -> None:
    _semear_tenant(repos)
    ana = replace(_user("user-1", "ana@x.com"), name=PersonName("Ana"))
    repos.usuarios.add(ana, _HASH)

    # As entidades editadas vêm sem nome: a edição de papel e situação não o apaga.
    repos.usuarios.update_active(replace(ana, name=None).deactivate())
    repos.usuarios.update_access(replace(ana, name=None), [])

    lido = repos.usuarios.find_by_id(UserId("user-1"))
    assert lido is not None
    assert (lido.name, lido.is_active) == (PersonName("Ana"), False)


def test_list_names_so_traz_a_conta_pedida_do_restaurante_que_tem_nome(
    repos: Repositorios,
) -> None:
    """Issue #437 — a desativada entra; a sem nome, a alheia e a do admin, não."""
    _dois_tenants_com_vinculos(repos)
    for conta in ("ger-a", "adm"):
        repos.usuarios.set_name(UserId(conta), PersonName("Zé Ø"))
    gerente = repos.usuarios.find_by_id(UserId("ger-a"))
    assert gerente is not None
    repos.usuarios.update_active(gerente.deactivate())
    todas = {UserId(conta) for conta in ("ger-a", "dono-a", "adm", "fantasma")}

    def nomes(tenant: str, contas: set[UserId]) -> dict[UserId, PersonName]:
        return dict(repos.usuarios.list_names(RestaurantId(tenant), contas))

    assert nomes("rest-a", todas) == {UserId("ger-a"): PersonName("Zé Ø")}
    assert nomes("rest-a", {UserId("dono-a")}) == {}
    assert nomes("rest-a", set()) == {}
    assert nomes("rest-b", todas) == {}


def test_set_name_de_conta_inexistente_levanta_e_nao_cria_linha(repos: Repositorios) -> None:
    with pytest.raises(UserNotFoundError):
        repos.usuarios.set_name(UserId("fantasma"), PersonName("Ana"))

    assert repos.usuarios.find_by_id(UserId("fantasma")) is None


def test_set_password_hash_de_usuario_inexistente_levanta(repos: Repositorios) -> None:
    """`UPDATE`, não upsert — e a mesma exceção nas duas implementações."""
    with pytest.raises(UserNotFoundError):
        repos.usuarios.set_password_hash(UserId("fantasma"), PasswordHash("hashed::x"))


def test_set_password_hash_de_usuario_inexistente_nao_cria_linha(repos: Repositorios) -> None:
    with pytest.raises(UserNotFoundError):
        repos.usuarios.set_password_hash(UserId("fantasma"), PasswordHash("hashed::x"))

    assert repos.usuarios.find_by_id(UserId("fantasma")) is None


def test_listagem_de_todos_os_restaurantes(repos: Repositorios) -> None:
    """Issue #282 (ADR 0.0.0029) — o diretório da plataforma; sem ordem prometida."""
    assert repos.restaurantes.list_all() == ()
    repos.restaurantes.add(Restaurant(id=RestaurantId("rest-x"), name="Xis"))
    repos.restaurantes.add(Restaurant(id=RestaurantId("rest-y"), name="Ypsilon"))

    listados = repos.restaurantes.list_all()

    assert isinstance(listados, tuple)
    assert sorted((r.id, r.name) for r in listados) == [("rest-x", "Xis"), ("rest-y", "Ypsilon")]


def test_sessao_por_id_nao_filtra_revogada(repos: Repositorios) -> None:
    """Issue #282 (ADR 0.0.0029) — `find_by_id`, sem filtro, como `find_by_fingerprint`."""
    _semear_tenant(repos)
    repos.usuarios.add(_user(), _HASH)
    sessao = Session(
        id=SessionId("sess-id"),
        user_id=UserId("user-1"),
        refresh_token_fingerprint="fp::id",
        issued_at=_NOW,
        expires_at=_NOW + timedelta(days=1),
        acting_tenant_id=RestaurantId("rest-a"),
    )
    repos.sessoes.add(sessao)
    repos.sessoes.revoke(sessao.id, _NOW)

    lida = repos.sessoes.find_by_id(SessionId("sess-id"))

    assert lida is not None
    assert lida.revoked_at == _NOW
    assert lida.acting_tenant_id == "rest-a"
    assert repos.sessoes.find_by_id(SessionId("fantasma")) is None
