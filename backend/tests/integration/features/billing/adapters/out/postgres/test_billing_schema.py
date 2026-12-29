"""O schema de billing no catálogo do Postgres, e as garantias do banco sem o adapter."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.billing.adapters.out.postgres.tables import (
    billing_metadata,
    subscription_charges,
    subscription_payments,
    subscriptions,
)

pytestmark = pytest.mark.integration

_ASSINATURA: dict[str, Any] = {
    "tenant_id": "t1",
    "trial_ends_on": None,
    "paid_through": date(2027, 2, 9),
    "billing_day": 10,
    "cancelled_on": None,
}
_PAGAMENTO: dict[str, Any] = {
    "tenant_id": "t1",
    "period_starts_on": date(2027, 1, 10),
    "period_ends_on": date(2027, 2, 9),
    "amount": Decimal("9999999.99"),
    "received_on": date(2027, 1, 10),
    "recorded_by": "admin-1",
    "recorded_at": datetime(2027, 1, 10, tzinfo=UTC),
}
# Stage 13.3
_COBRANCA: dict[str, Any] = {
    "reference": "ref-1",
    "tenant_id": "t1",
    "requested_by": "dono-1",
    "payer_reference": "payer-1",
    "method": "pix",
    "amount": Decimal("9999999.99"),
    "due_on": date(2027, 1, 11),
    "created_at": datetime(2027, 1, 10, tzinfo=UTC),
    "provider_reference": None,
    "paid_period_starts_on": None,
    "closed_at": None,
}
_COLUNAS = {
    "subscriptions": set(_ASSINATURA),
    "subscription_payments": set(_PAGAMENTO),
    "subscription_charges": set(_COBRANCA),
    # Stage 13.5: o cadastro público, anterior a qualquer cobrança.
    "signups": {
        "tenant_id",
        "restaurant_name",
        "owner_name",
        "owner_email",
        "link_fingerprint",
        "terms_version",
        "accepted_at",
        "expires_at",
        "confirmed_at",
    },
    "signup_attempts": {"id", "kind", "subject", "attempted_at"},
}


def test_a_migration_criou_as_colunas_e_os_nomes_de_tables_py(engine: Engine) -> None:
    with engine.connect() as conexao:
        contexto = MigrationContext.configure(
            conexao,
            opts={
                "compare_type": True,
                "include_object": lambda _objeto, nome, tipo, _refletido, _outro: (
                    tipo != "table" or nome in billing_metadata.tables
                ),
            },
        )
        assert compare_metadata(contexto, billing_metadata) == []
        nomes = {
            linha[0]
            for linha in conexao.execute(
                text(
                    "SELECT conname FROM pg_constraint WHERE contype <> 'n' AND conrelid IN "
                    "('subscriptions'::regclass, 'subscription_payments'::regclass, "
                    "'subscription_charges'::regclass, 'signups'::regclass, "
                    "'signup_attempts'::regclass)"
                )
            )
        }
    declarados = {
        str(c.name) for tabela in billing_metadata.tables.values() for c in tabela.constraints
    }
    assert nomes == declarados


def test_nenhuma_coluna_guarda_dado_de_cartao(engine: Engine) -> None:
    """Contra o banco real, por igualdade: coluna nova passa por aqui e por quem revisa."""
    with engine.connect() as conexao:
        linhas = conexao.execute(
            text(
                "SELECT table_name, column_name FROM information_schema.columns "
                "WHERE table_name = ANY(:tabelas)"
            ),
            {"tabelas": list(_COLUNAS)},
        ).all()
    assert set(_COLUNAS) == set(billing_metadata.tables)
    for tabela, colunas in _COLUNAS.items():
        assert {linha[1] for linha in linhas if linha[0] == tabela} == colunas


def _definicoes(conexao: Connection, tabela: str) -> dict[str, str]:
    linhas = conexao.execute(
        text(
            "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE contype = 'c' AND conrelid = to_regclass(:tabela)"
        ),
        {"tabela": tabela},
    )
    return {linha[0]: linha[1] for linha in linhas}


def test_as_check_do_banco_sao_as_de_tables_py(banco_limpo: Engine) -> None:
    """A mesma `CHECK`, recriada do texto de `tables.py`, tem a mesma definição no catálogo."""
    with banco_limpo.connect() as conexao:
        for tabela in billing_metadata.sorted_tables:
            do_banco = _definicoes(conexao, f"public.{tabela.name}")
            conexao.execute(text("CREATE SCHEMA espelho"))
            conexao.execute(text("SET LOCAL search_path TO espelho"))
            billing_metadata.create_all(conexao)
            declaradas = _definicoes(conexao, f"espelho.{tabela.name}")
            conexao.rollback()
            assert do_banco == declaradas
            # `signups` (Stage 13.5) não tem `CHECK`.
            assert do_banco or tabela.name == "signups"


def _grava(
    engine: Engine, assinatura: dict[str, Any] | None = None, *pagamentos: dict[str, Any]
) -> None:
    with engine.begin() as conexao:
        conexao.execute(subscriptions.insert().values({**_ASSINATURA, **(assinatura or {})}))
        for pagamento in pagamentos:
            conexao.execute(subscription_payments.insert().values({**_PAGAMENTO, **pagamento}))


def test_as_linhas_legais_entram(banco_limpo: Engine) -> None:
    _grava(banco_limpo, {}, {}, {"period_starts_on": date(2027, 2, 9), "amount": Decimal("0.01")})
    _grava(banco_limpo, {"tenant_id": "t2", "paid_through": None, "billing_day": None})


@pytest.mark.parametrize(
    ("assinatura", "pagamentos", "constraint"),
    [
        ({"billing_day": None}, [], "ck_subscriptions_billing_day_iff_paid"),
        ({"paid_through": None}, [], "ck_subscriptions_billing_day_iff_paid"),
        ({"billing_day": 0}, [], "ck_subscriptions_billing_day_range"),
        ({"billing_day": 32}, [], "ck_subscriptions_billing_day_range"),
        ({}, [{}, {}], "pk_subscription_payments"),
        ({}, [{"tenant_id": "t2"}], "fk_subscription_payments_subscription"),
        ({}, [{"amount": Decimal(0)}], "ck_subscription_payments_amount_positive"),
        ({}, [{"period_ends_on": date(2027, 1, 9)}], "ck_subscription_payments_period_order"),
    ],
)
def test_a_linha_incoerente_e_recusada_pelo_banco(
    banco_limpo: Engine,
    assinatura: dict[str, Any],
    pagamentos: list[dict[str, Any]],
    constraint: str,
) -> None:
    with pytest.raises(IntegrityError, match=constraint):
        _grava(banco_limpo, assinatura, *pagamentos)


def test_assinatura_com_pagamento_nao_se_apaga(banco_limpo: Engine) -> None:
    _grava(banco_limpo, {}, {})

    with (
        pytest.raises(IntegrityError, match="fk_subscription_payments_subscription"),
        banco_limpo.begin() as conexao,
    ):
        conexao.execute(subscriptions.delete())


# --- cobranças (Stage 13.3) ------------------------------------------------------------------


def _cobra(engine: Engine, *cobrancas: dict[str, Any]) -> None:
    _grava(engine, {}, {})
    with engine.begin() as conexao:
        for numero, cobranca in enumerate(cobrancas):
            linha = {**_COBRANCA, "reference": f"ref-{numero}", **cobranca}
            conexao.execute(subscription_charges.insert().values(linha))


_PAGA = {"paid_period_starts_on": date(2027, 1, 10)}
_ENCERRADA = {"closed_at": datetime(2027, 1, 11, tzinfo=UTC)}


def test_as_cobrancas_legais_entram(banco_limpo: Engine) -> None:
    """Uma pendente por restaurante, ao lado das pagas e das encerradas."""
    _cobra(
        banco_limpo,
        {},
        {**_PAGA, "provider_reference": "pay-1"},
        {**_ENCERRADA, "provider_reference": "pay-2", "method": "boleto"},
        {**_ENCERRADA, "method": "credit_card"},
        {"tenant_id": "t2"},
    )


@pytest.mark.parametrize(
    ("cobrancas", "constraint"),
    [
        ([{}, {}], "uq_subscription_charges_one_pending"),
        ([_PAGA, _PAGA], "uq_subscription_charges_paid_period"),
        (
            [{"provider_reference": "p"}, {"provider_reference": "p", "tenant_id": "t2"}],
            "uq_subscription_charges_provider_reference",
        ),
        ([{"reference": "r"}, {**_ENCERRADA, "reference": "r"}], "pk_subscription_charges"),
        ([{"paid_period_starts_on": date(2027, 3, 1)}], "fk_subscription_charges_payment"),
        ([{**_PAGA, "tenant_id": "t2"}], "fk_subscription_charges_payment"),
        ([{"amount": Decimal(0)}], "ck_subscription_charges_amount_positive"),
        ([{"method": "4111111111111111"}], "ck_subscription_charges_method"),
    ],
)
def test_a_cobranca_incoerente_e_recusada_pelo_banco(
    banco_limpo: Engine, cobrancas: list[dict[str, Any]], constraint: str
) -> None:
    with pytest.raises(IntegrityError, match=constraint):
        _cobra(banco_limpo, *cobrancas)
