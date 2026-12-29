"""Adapter Postgres de `SubscriptionRepository` — L-SU1 a L-SU4 (ADR 13.1.0002).

**Registrar pagamento é uma transação com a assinatura do restaurante travada**
(`pg_advisory_xact_lock`, a forma do ADR 4.4.0003). O lock é por chave, e não `FOR UPDATE`,
porque o primeiro pagamento de um restaurante não tem linha para travar. Ele vem antes das duas
leituras: em `READ COMMITTED` a leitura seguinte já vê o que o pagamento anterior comitou, então
dois pedidos iguais ao mesmo tempo dão um pagamento só, e o segundo o recebe como repetição.
"""

from collections.abc import Callable, Iterable, Mapping
from datetime import date

from sqlalchemy import Connection, Engine, func, select
from sqlalchemy.dialects.postgresql import insert

from restaurant_hub.features.billing.adapters.out.postgres import mappers
from restaurant_hub.features.billing.adapters.out.postgres.tables import (
    subscription_payments,
    subscriptions,
)
from restaurant_hub.features.billing.domain.entities.payment import Payment
from restaurant_hub.features.billing.domain.entities.subscription import (
    Settlement,
    Subscription,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId

# O prefixo separa este lock dos de escala e de estoque, que usam o mesmo espaço de chaves.
_LOCK_KEY_PREFIX = "subscription\x1f"


class PostgresSubscriptionRepository:
    """Implementação PostgreSQL do port `SubscriptionRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def find_by_tenant(self, tenant_id: TenantId) -> Subscription:
        """L-SU1."""
        with self._engine.connect() as connection:
            return self._subscription(connection, tenant_id)

    def list_by_tenants(self, tenant_ids: Iterable[TenantId]) -> Mapping[TenantId, Subscription]:
        """L-SU1 — uma consulta, e a ausência preenchida aqui."""
        asked = tuple(tenant_ids)
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(subscriptions).where(subscriptions.c.tenant_id.in_(asked))
            ).all()
        stored = {TenantId(row.tenant_id): mappers.row_to_subscription(row) for row in rows}
        return {tenant_id: stored.get(tenant_id, Subscription(tenant_id)) for tenant_id in asked}

    def record_payment(
        self,
        tenant_id: TenantId,
        starts_on: date,
        settle: Callable[[Subscription, Payment | None], Settlement],
    ) -> Settlement:
        """L-SU2 e L-SU3: trava, lê, decide e grava os dois na mesma transação."""
        with self._engine.begin() as connection:
            self.lock(connection, tenant_id)
            settlement = settle(
                self._subscription(connection, tenant_id),
                self._payment(connection, tenant_id, starts_on),
            )
            if not settlement.already_recorded:
                self._write(connection, settlement)
        return settlement

    @staticmethod
    def _subscription(connection: Connection, tenant_id: TenantId) -> Subscription:
        row = connection.execute(
            select(subscriptions).where(subscriptions.c.tenant_id == tenant_id)
        ).one_or_none()
        return Subscription(tenant_id) if row is None else mappers.row_to_subscription(row)

    @staticmethod
    def _payment(connection: Connection, tenant_id: TenantId, starts_on: date) -> Payment | None:
        row = connection.execute(
            select(subscription_payments).where(
                subscription_payments.c.tenant_id == tenant_id,
                subscription_payments.c.period_starts_on == starts_on,
            )
        ).one_or_none()
        return None if row is None else mappers.row_to_payment(row)

    @staticmethod
    def _write(connection: Connection, settlement: Settlement) -> None:
        """A assinatura antes do pagamento, que a referencia."""
        values = mappers.subscription_to_row(settlement.subscription)
        connection.execute(
            insert(subscriptions)
            .values(values)
            .on_conflict_do_update(constraint=subscriptions.primary_key, set_=values)
        )
        connection.execute(
            subscription_payments.insert().values(mappers.payment_to_row(settlement.payment))
        )

    # ---- para quem grava o pagamento junto com outra linha (Stage 13.3) ----------------------

    @staticmethod
    def lock(connection: Connection, tenant_id: TenantId) -> None:
        """Trava a assinatura do restaurante até o fim da transação."""
        connection.execute(
            select(
                func.pg_advisory_xact_lock(func.hashtextextended(_LOCK_KEY_PREFIX + tenant_id, 0))
            )
        )

    @classmethod
    def settle_locked(
        cls,
        connection: Connection,
        tenant_id: TenantId,
        decide: Callable[[Subscription], Settlement],
    ) -> Settlement:
        """Decide e grava na transação de quem chama, que já travou com `lock`."""
        settlement = decide(cls._subscription(connection, tenant_id))
        cls._write(connection, settlement)
        return settlement
