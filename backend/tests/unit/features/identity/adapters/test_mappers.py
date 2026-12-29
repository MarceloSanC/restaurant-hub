"""Testes dos mappers — sem banco.

Concentram-se nas duas regras que a persistência pode furar em silêncio: a
reidratação passar pelo construtor (revalidando invariantes) e o datetime
atravessar a fronteira aware em UTC.
"""

from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from restaurant_hub.features.identity.adapters.out.postgres import mappers
from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash, SessionId
from restaurant_hub.features.identity.application.dtos.session import Session
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidRoleError,
    MissingTenantError,
    PlatformAdminTenantError,
)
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

pytestmark = pytest.mark.unit

_NOW = datetime(2026, 7, 19, 12, 0, tzinfo=UTC)
_HASH = PasswordHash("hashed::s3nha")


def _linha(**campos: object) -> SimpleNamespace:
    """Linha do SQLAlchemy é acessada por atributo — `SimpleNamespace` basta."""
    return SimpleNamespace(**campos)


# ---------------------------------------------------------------------------
# Round-trip fiel
# ---------------------------------------------------------------------------


def test_restaurante_faz_round_trip_com_name_verbatim() -> None:
    """`name` não é normalizado na persistência (ADR 2.3.0005).

    Normalizar aqui tornaria `add` lossy e faria o adapter divergir do fake, que
    guarda verbatim — a classe de bug que os contract tests existem para eliminar.
    """
    restaurante = Restaurant(id=RestaurantId("rest-1"), name="  Cantina  ")

    linha = mappers.restaurant_to_row(restaurante)
    assert linha["name"] == "  Cantina  "

    de_volta = mappers.row_to_restaurant(_linha(**linha))
    assert de_volta.id == "rest-1"
    assert de_volta.name == "  Cantina  "


def test_unidade_faz_round_trip() -> None:
    unidade = Unit(id=UnitId("unit-1"), restaurant_id=RestaurantId("rest-1"), name="Centro")
    de_volta = mappers.row_to_unit(_linha(**mappers.unit_to_row(unidade)))
    assert (de_volta.id, de_volta.restaurant_id, de_volta.name) == (
        "unit-1",
        "rest-1",
        "Centro",
    )
    assert de_volta.timezone == "America/Sao_Paulo"


def test_unidade_leva_o_fuso_na_linha_e_o_traz_de_volta() -> None:
    """Issue #198 — o fuso não default sobrevive à ida e à volta, sem cair no default."""
    unidade = Unit(
        id=UnitId("unit-1"),
        restaurant_id=RestaurantId("rest-1"),
        name="Centro",
        timezone="America/Manaus",
    )
    linha = mappers.unit_to_row(unidade)
    assert linha["timezone"] == "America/Manaus"
    assert mappers.row_to_unit(_linha(**linha)).timezone == "America/Manaus"


def test_unidade_com_fuso_fora_da_base_reidrata_sem_levantar() -> None:
    """Auditoria do PR #232 — chave gravada que saiu da base IANA (`US/Pacific-New`,
    removida na 2020b) volta como gravada.

    Levantar aqui seria levantar no `find_by_id` que o `AuthorizeActionUseCase`
    chama antes da checagem de tenant: a autorização da unidade viraria 422 com a
    chave no corpo.
    """
    linha = _linha(id="unit-1", restaurant_id="rest-1", name="Centro", timezone="US/Pacific-New")
    assert mappers.row_to_unit(linha).timezone == "US/Pacific-New"


def test_usuario_faz_round_trip_e_o_hash_viaja_ao_lado() -> None:
    """`User` não carrega senha; o hash é coluna da mesma linha (DTO da 2.2)."""
    user = User(
        id=UserId("user-1"),
        email=Email("dono@x.com"),
        role=Role.OWNER,
        tenant_id=RestaurantId("rest-1"),
    )

    linha = mappers.user_to_row(user, _HASH)
    assert linha["password_hash"] == _HASH
    assert linha["role"] == "owner"

    de_volta = mappers.row_to_user(_linha(**linha))
    assert de_volta.id == "user-1"
    assert de_volta.email == Email("dono@x.com")
    assert de_volta.role is Role.OWNER
    assert de_volta.tenant_id == "rest-1"


@pytest.mark.parametrize("is_active", [True, False])
def test_a_situacao_da_conta_faz_round_trip(is_active: bool) -> None:
    """Issue #259 — perdê-la na leitura devolveria o acesso de uma conta desativada."""
    user = User(
        id=UserId("user-1"),
        email=Email("ana@x.com"),
        role=Role.EMPLOYEE,
        tenant_id=RestaurantId("rest-1"),
        is_active=is_active,
    )

    linha = mappers.user_to_row(user, _HASH)

    assert linha["is_active"] is is_active
    assert mappers.row_to_user(_linha(**linha)).is_active is is_active


@pytest.mark.parametrize("nome", [PersonName("Zé Ø"), None])
def test_o_nome_da_conta_faz_round_trip(nome: PersonName | None) -> None:
    user = User(
        id=UserId("user-1"),
        email=Email("ana@x.com"),
        role=Role.EMPLOYEE,
        tenant_id=RestaurantId("rest-1"),
        name=nome,
    )

    linha = mappers.user_to_row(user, _HASH)

    assert linha["name"] == (None if nome is None else "Zé Ø")
    assert mappers.row_to_user(_linha(**linha)).name == nome


def test_platform_admin_faz_round_trip_com_tenant_nulo() -> None:
    admin = User(
        id=UserId("admin-1"),
        email=Email("adm@x.com"),
        role=Role.PLATFORM_ADMIN,
        tenant_id=None,
    )
    linha = mappers.user_to_row(admin, _HASH)
    assert linha["tenant_id"] is None

    de_volta = mappers.row_to_user(_linha(**linha))
    assert de_volta.tenant_id is None
    assert de_volta.role is Role.PLATFORM_ADMIN


def test_vinculo_recebe_o_tenant_de_quem_grava() -> None:
    """`UnitMembership` só carrega dois ids; o tenant vem do repositório."""
    vinculo = UnitMembership(user_id=UserId("user-1"), unit_id=UnitId("unit-1"))

    linha = mappers.membership_to_row(vinculo, RestaurantId("rest-1"))
    assert linha == {"user_id": "user-1", "unit_id": "unit-1", "tenant_id": "rest-1"}

    assert mappers.row_to_membership(_linha(**linha)) == vinculo


def test_sessao_faz_round_trip_e_nao_carrega_valor_de_token() -> None:
    sessao = Session(
        id=SessionId("sess-1"),
        user_id=UserId("user-1"),
        refresh_token_fingerprint="fp::abc",
        issued_at=_NOW,
        expires_at=_NOW + timedelta(days=7),
    )
    linha = mappers.session_to_row(sessao)

    assert set(linha) == {
        "id",
        "user_id",
        "refresh_token_fingerprint",
        "issued_at",
        "expires_at",
        "revoked_at",
        # Issue #282 (ADR 0.0.0029): o restaurante da sessão de acesso como dono.
        "acting_tenant_id",
    }
    assert mappers.row_to_session(_linha(**linha)) == sessao


def test_sessao_de_acesso_faz_round_trip_do_restaurante() -> None:
    sessao = Session(
        id=SessionId("sess-acesso"),
        user_id=UserId("adm"),
        refresh_token_fingerprint="fp::acesso",
        issued_at=_NOW,
        expires_at=_NOW + timedelta(days=7),
        acting_tenant_id=RestaurantId("rest-1"),
    )
    linha = mappers.session_to_row(sessao)

    assert linha["acting_tenant_id"] == "rest-1"
    assert mappers.row_to_session(_linha(**linha)).acting_tenant_id == "rest-1"


# ---------------------------------------------------------------------------
# Reidratação passa pelo construtor — I1 / CA15
# ---------------------------------------------------------------------------


def test_linha_com_platform_admin_e_tenant_levanta_ao_ler() -> None:
    """Linha inconsistente falha ALTO na leitura (I1).

    É a proteção que a auditoria da 2.1 pediu: se o mapper contornasse o
    construtor, esta linha voltaria como um `User` inválido e o resto do sistema o
    trataria como legítimo — um `platform_admin` com tenant enxergando o tenant.
    """
    with pytest.raises(PlatformAdminTenantError):
        mappers.row_to_user(
            _linha(
                id="admin-1",
                email="adm@x.com",
                role="platform_admin",
                tenant_id="rest-1",
                password_hash=_HASH,
                is_active=True,
                name=None,
            )
        )


def test_linha_de_papel_de_restaurante_sem_tenant_levanta_ao_ler() -> None:
    with pytest.raises(MissingTenantError):
        mappers.row_to_user(
            _linha(
                id="user-1",
                email="dono@x.com",
                role="owner",
                tenant_id=None,
                password_hash=_HASH,
                is_active=True,
                name=None,
            )
        )


def test_linha_com_papel_desconhecido_levanta_antes_de_construir_o_usuario() -> None:
    """`Role.from_string` roda primeiro — a ordem é parte da especificação (§6)."""
    with pytest.raises(InvalidRoleError):
        mappers.row_to_user(
            _linha(
                id="user-1",
                email="dono@x.com",
                role="wizard",
                tenant_id="rest-1",
                password_hash=_HASH,
                is_active=True,
                name=None,
            )
        )


def test_linha_com_id_vazio_levanta_ao_ler() -> None:
    with pytest.raises(InvalidIdentifierError):
        mappers.row_to_user(
            _linha(
                id="   ",
                email="dono@x.com",
                role="owner",
                tenant_id="rest-1",
                password_hash=_HASH,
                is_active=True,
                name=None,
            )
        )


def test_precedencia_papel_invalido_vence_tenant_inconsistente() -> None:
    """Com duas violações simultâneas, quem levanta é a checagem que roda antes.

    Fixar a precedência evita que a exceção observada dependa de detalhe de
    implementação — o finding de "precedência não especificada" da 2.1 aplicado à
    fronteira de leitura.
    """
    with pytest.raises(InvalidRoleError):
        mappers.row_to_user(
            _linha(
                id="user-1",
                email="dono@x.com",
                role="wizard",
                tenant_id=None,
                password_hash=_HASH,
                is_active=True,
                name=None,
            )
        )


def test_precedencia_papel_invalido_vence_email_malformado() -> None:
    """`Role.from_string` roda ANTES de `Email` — §6 fixa essa ordem.

    Este é o par que a ordem dos argumentos do construtor não protege: se o mapper
    montar `User(...)` com `email=` escrito antes de `role=`, Python avalia os
    argumentos na ordem da FONTE e o chamador vê `InvalidEmailError` onde a spec
    manda `InvalidRoleError`. Manter os dois eixos corrompidos na mesma linha é o
    único jeito de a precedência ficar observável — com um eixo só, qualquer ordem
    passa.
    """
    with pytest.raises(InvalidRoleError):
        mappers.row_to_user(
            _linha(
                id="user-1",
                email="nao-e-email",
                role="wizard",
                tenant_id="rest-1",
                password_hash=_HASH,
                is_active=True,
                name=None,
            )
        )


def test_precedencia_id_vazio_vence_iff_de_platform_admin() -> None:
    """Dentro de `__post_init__`, id vazio roda ANTES do iff de tenancy.

    O concept §6 fixa a ordem interna de `User.__post_init__` como id vazio → iff
    de `platform_admin` → tenant ausente, e o docstring de `row_to_user`
    repete a afirmação. Até aqui nada a provava: os testes de reidratação corrompem
    **um** eixo por vez, e com um eixo só qualquer ordem passa — trocar as duas
    primeiras checagens de lugar não derrubava teste nenhum.

    Esta linha viola os dois eixos ao mesmo tempo (id em branco **e**
    `platform_admin` com tenant), então só a ordem decide qual exceção o chamador
    vê; a spec manda `InvalidIdentifierError`.

    `__post_init__` é código da 2.1, fora da camada-alvo desta Stage: o gate entra
    aqui, na fronteira de leitura, sem tocar no domínio. Ver §7 do technical.
    """
    with pytest.raises(InvalidIdentifierError):
        mappers.row_to_user(
            _linha(
                id="   ",
                email="adm@x.com",
                role="platform_admin",
                tenant_id="rest-1",
                password_hash=_HASH,
                is_active=True,
                name=None,
            )
        )


# ---------------------------------------------------------------------------
# Fuso — I10
# ---------------------------------------------------------------------------


def test_datetime_lido_em_outro_fuso_volta_em_utc() -> None:
    """O psycopg devolve `timestamptz` no fuso da SESSÃO, não em UTC.

    Sem normalizar, o mesmo instante voltaria como `-03:00` numa máquina em
    São Paulo e `+00:00` no runner — e `is_active` passaria a depender do fuso de
    quem consulta. Verificado empiricamente contra o Postgres na Fase 3A.
    """
    sao_paulo = timezone(timedelta(hours=-3))
    em_sao_paulo = _NOW.astimezone(sao_paulo)

    sessao = mappers.row_to_session(
        _linha(
            id="sess-1",
            user_id="user-1",
            refresh_token_fingerprint="fp::abc",
            issued_at=em_sao_paulo,
            expires_at=em_sao_paulo + timedelta(days=7),
            revoked_at=None,
            acting_tenant_id=None,
        )
    )

    assert sessao.issued_at.tzinfo == UTC
    assert sessao.expires_at.tzinfo == UTC
    # Mesmo instante, fuso normalizado.
    assert sessao.issued_at == _NOW


def test_datetime_naive_e_interpretado_como_utc() -> None:
    """Robustez: naive vindo do banco vira aware em UTC, nunca fica naive.

    Deixar passar naive faria `is_active` comparar naive com aware e levantar
    `TypeError` no meio de uma renovação de token.
    """
    sessao = mappers.row_to_session(
        _linha(
            id="sess-1",
            user_id="user-1",
            refresh_token_fingerprint="fp::abc",
            issued_at=datetime(2026, 7, 19, 12, 0),
            expires_at=datetime(2026, 7, 26, 12, 0),
            revoked_at=None,
            acting_tenant_id=None,
        )
    )
    assert sessao.issued_at.tzinfo == UTC
    assert sessao.is_active(_NOW) is True


def test_revoked_at_nulo_continua_nulo() -> None:
    sessao = mappers.row_to_session(
        _linha(
            id="sess-1",
            user_id="user-1",
            refresh_token_fingerprint="fp::abc",
            issued_at=_NOW,
            expires_at=_NOW + timedelta(days=7),
            revoked_at=None,
            acting_tenant_id=None,
        )
    )
    assert sessao.revoked_at is None


def test_revoked_at_preenchido_volta_em_utc() -> None:
    sao_paulo = timezone(timedelta(hours=-3))
    sessao = mappers.row_to_session(
        _linha(
            id="sess-1",
            user_id="user-1",
            refresh_token_fingerprint="fp::abc",
            issued_at=_NOW,
            expires_at=_NOW + timedelta(days=7),
            revoked_at=_NOW.astimezone(sao_paulo),
            acting_tenant_id=None,
        )
    )
    assert sessao.revoked_at is not None
    assert sessao.revoked_at.tzinfo == UTC
    assert sessao.revoked_at == _NOW
