"""Schema PostgreSQL do BC billing, em SQLAlchemy Core — a fonte única dele.

As migrations `0019_billing` e `0025_subscription_charges` são o registro congelado. As tabelas:

1. **`subscriptions`** — uma linha por restaurante que já pagou, ou que tem teste com prazo.
   Restaurante sem linha está em teste sem prazo (ADR 13.1.0001), e por isso a migration não
   preenche nada. O estado não tem coluna: ele se calcula das datas.
2. **`subscription_payments`** — os períodos pagos. A PK `(tenant_id, period_starts_on)` é a
   identidade do pagamento (ADR 13.1.0002): o banco recusa o segundo do mesmo período mesmo a
   quem contornar o lock. **Nenhuma coluna guarda dado de cartão.**
3. **`subscription_charges`** — as cobranças pedidas ao provedor (Stage 13.3, ADR 13.3.0001). O
   índice parcial deixa uma pendente por restaurante, e o par com o período faz cada cobrança
   pagar um só. De quem paga fica só a referência no provedor, sem nome, documento nem e-mail.

Nenhuma FK atravessa o bounded context (ADR 3.3.0002): `tenant_id` e `recorded_by` são texto
opaco.
"""

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    ForeignKeyConstraint,
    Identity,
    Index,
    MetaData,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    Table,
    Text,
    UniqueConstraint,
    text,
)

# `MetaData` próprio do BC, somado aos outros em `migrations/env.py`.
billing_metadata = MetaData()


subscriptions = Table(
    "subscriptions",
    billing_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("trial_ends_on", Date, nullable=True),
    Column("paid_through", Date, nullable=True),
    Column("billing_day", SmallInteger, nullable=True),
    Column("cancelled_on", Date, nullable=True),
    PrimaryKeyConstraint("tenant_id", name="pk_subscriptions"),
    CheckConstraint(
        "(paid_through IS NULL) = (billing_day IS NULL)",
        name="ck_subscriptions_billing_day_iff_paid",
    ),
    CheckConstraint("billing_day BETWEEN 1 AND 31", name="ck_subscriptions_billing_day_range"),
)


subscription_payments = Table(
    "subscription_payments",
    billing_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("period_starts_on", Date, nullable=False),
    Column("period_ends_on", Date, nullable=False),
    Column("amount", Numeric(9, 2), nullable=False),
    Column("received_on", Date, nullable=False),
    Column("recorded_by", Text, nullable=False),
    Column("recorded_at", TIMESTAMP(timezone=True), nullable=False),
    PrimaryKeyConstraint("tenant_id", "period_starts_on", name="pk_subscription_payments"),
    ForeignKeyConstraint(
        ["tenant_id"],
        ["subscriptions.tenant_id"],
        name="fk_subscription_payments_subscription",
        ondelete="RESTRICT",
    ),
    CheckConstraint("amount > 0", name="ck_subscription_payments_amount_positive"),
    CheckConstraint(
        "period_ends_on >= period_starts_on", name="ck_subscription_payments_period_order"
    ),
)


# --- Stage 13.5: cadastro público (migration `0024_signups`) ---

# O pedido de cadastro. Sem FK para `subscriptions`: o cadastro existe antes do teste. O valor do
# link não tem coluna, só a impressão digital dele.
signups = Table(
    "signups",
    billing_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("restaurant_name", Text, nullable=False),
    Column("owner_name", Text, nullable=False),
    Column("owner_email", Text, nullable=False),
    Column("terms_version", Text, nullable=False),
    Column("accepted_at", TIMESTAMP(timezone=True), nullable=False),
    Column("link_fingerprint", Text, nullable=False),
    Column("expires_at", TIMESTAMP(timezone=True), nullable=False),
    Column("confirmed_at", TIMESTAMP(timezone=True), nullable=True),
    PrimaryKeyConstraint("tenant_id", name="pk_signups"),
    UniqueConstraint("link_fingerprint", name="uq_signups_link_fingerprint"),
)


# As tentativas dentro da janela do limite. `subject` é o endereço de rede ou o e-mail; a linha é
# apagada quando sai da janela.
signup_attempts = Table(
    "signup_attempts",
    billing_metadata,
    Column("id", BigInteger, Identity(always=True), nullable=False),
    Column("kind", Text, nullable=False),
    Column("subject", Text, nullable=False),
    Column("attempted_at", TIMESTAMP(timezone=True), nullable=False),
    PrimaryKeyConstraint("id", name="pk_signup_attempts"),
    CheckConstraint("kind IN ('origin', 'email')", name="ck_signup_attempts_kind_known"),
    Index("ix_signup_attempts_subject", "kind", "subject"),
)


# Stage 13.3 — o que pedimos ao provedor, gravado antes de pedir.
subscription_charges = Table(
    "subscription_charges",
    billing_metadata,
    Column("reference", Text, nullable=False),
    Column("tenant_id", Text, nullable=False),
    Column("requested_by", Text, nullable=False),
    Column("payer_reference", Text, nullable=False),
    Column("method", Text, nullable=False),
    Column("amount", Numeric(9, 2), nullable=False),
    Column("due_on", Date, nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
    Column("provider_reference", Text, nullable=True),
    Column("paid_period_starts_on", Date, nullable=True),
    Column("closed_at", TIMESTAMP(timezone=True), nullable=True),
    PrimaryKeyConstraint("reference", name="pk_subscription_charges"),
    UniqueConstraint("provider_reference", name="uq_subscription_charges_provider_reference"),
    UniqueConstraint(
        "tenant_id", "paid_period_starts_on", name="uq_subscription_charges_paid_period"
    ),
    ForeignKeyConstraint(
        ["tenant_id", "paid_period_starts_on"],
        ["subscription_payments.tenant_id", "subscription_payments.period_starts_on"],
        name="fk_subscription_charges_payment",
        ondelete="RESTRICT",
    ),
    CheckConstraint("amount > 0", name="ck_subscription_charges_amount_positive"),
    CheckConstraint(
        "method IN ('credit_card', 'pix', 'boleto')", name="ck_subscription_charges_method"
    ),
    Index(
        "uq_subscription_charges_one_pending",
        "tenant_id",
        unique=True,
        postgresql_where=text("paid_period_starts_on IS NULL AND closed_at IS NULL"),
    ),
)
