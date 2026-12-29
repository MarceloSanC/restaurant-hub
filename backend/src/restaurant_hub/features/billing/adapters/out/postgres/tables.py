"""Schema PostgreSQL do BC billing, em SQLAlchemy Core — a fonte única dele.

A migration `0019_billing` é o registro congelado. Duas tabelas:

1. **`subscriptions`** — uma linha por restaurante que já pagou, ou que tem teste com prazo.
   Restaurante sem linha está em teste sem prazo (ADR 13.1.0001), e por isso a migration não
   preenche nada. O estado não tem coluna: ele se calcula das datas.
2. **`subscription_payments`** — os períodos pagos. A PK `(tenant_id, period_starts_on)` é a
   identidade do pagamento (ADR 13.1.0002): o banco recusa o segundo do mesmo período mesmo a
   quem contornar o lock. **Nenhuma coluna guarda dado de cartão.**

Nenhuma FK atravessa o bounded context (ADR 3.3.0002): `tenant_id` e `recorded_by` são texto
opaco.
"""

from sqlalchemy import (
    TIMESTAMP,
    CheckConstraint,
    Column,
    Date,
    ForeignKeyConstraint,
    MetaData,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    Table,
    Text,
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
