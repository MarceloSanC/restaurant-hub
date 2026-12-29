"""Adapter Postgres de `ChargeRepository` — L-CH1 a L-CH5 (ADR 13.3.0001).

São dois locks por restaurante, e um nunca espera o outro. O da **assinatura**, o mesmo de
`PostgresSubscriptionRepository`, cobre a decisão de `settle`. O do **pedido** (`issuing`) dura a
conversa com o provedor, e por isso não espera: quem chega depois é recusado na hora, e o aviso de
pagamento, que só usa o primeiro, nunca fica preso atrás dela.

O lock do pedido fica numa **conexão própria, fora do pool**: quem o segura ainda pede outra conexão
para gravar, e uma dúzia de pedidos lentos esgotaria o pool da API esperando uns pelos outros.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy import Engine, create_engine, func, select, update
from sqlalchemy.pool import NullPool

from restaurant_hub.features.billing.adapters.out.postgres import mappers
from restaurant_hub.features.billing.adapters.out.postgres.subscription_repository import (
    PostgresSubscriptionRepository,
)
from restaurant_hub.features.billing.adapters.out.postgres.tables import subscription_charges
from restaurant_hub.features.billing.application.errors import ChargeInProgressError
from restaurant_hub.features.billing.application.ports.out.charge_repository import (
    ChargeSettlement,
)
from restaurant_hub.features.billing.domain.entities.charge import SubscriptionCharge
from restaurant_hub.features.billing.domain.entities.subscription import (
    Settlement,
    Subscription,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId

_ISSUING_KEY_PREFIX = "subscription-charge\x1f"

_charges = subscription_charges.c


class PostgresChargeRepository:
    """Implementação PostgreSQL do port `ChargeRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._issuing_engine = create_engine(engine.url, poolclass=NullPool)

    @contextmanager
    def issuing(self, tenant_id: TenantId) -> Iterator[None]:
        """L-CH2: o lock é da transação, e solta sozinho se a conexão cair."""
        with self._issuing_engine.begin() as connection:
            key = func.hashtextextended(_ISSUING_KEY_PREFIX + tenant_id, 0)
            if not connection.execute(select(func.pg_try_advisory_xact_lock(key))).scalar_one():
                raise ChargeInProgressError
            yield

    def find_pending(self, tenant_id: TenantId) -> SubscriptionCharge | None:
        """L-CH1: o índice parcial garante no máximo uma."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(subscription_charges).where(
                    _charges.tenant_id == tenant_id,
                    _charges.paid_period_starts_on.is_(None),
                    _charges.closed_at.is_(None),
                )
            ).one_or_none()
        return None if row is None else mappers.row_to_charge(row)

    def add(self, charge: SubscriptionCharge) -> None:
        """L-CH1."""
        with self._engine.begin() as connection:
            connection.execute(subscription_charges.insert().values(mappers.charge_to_row(charge)))

    def attach_provider_reference(self, reference: str, provider_reference: str) -> None:
        """Repetir com a mesma identidade não muda nada."""
        with self._engine.begin() as connection:
            connection.execute(
                update(subscription_charges)
                .where(_charges.reference == reference)
                .values(provider_reference=provider_reference)
            )

    def close(self, reference: str, closed_at: datetime) -> None:
        """L-CH5: fica o instante do primeiro encerramento."""
        with self._engine.begin() as connection:
            connection.execute(
                update(subscription_charges)
                .where(_charges.reference == reference, _charges.closed_at.is_(None))
                .values(closed_at=closed_at)
            )

    def settle(
        self,
        reference: str,
        provider_reference: str,
        decide: Callable[[Subscription], Settlement],
    ) -> ChargeSettlement:
        """L-CH3 e L-CH4: trava a assinatura e só então lê se a cobrança já pagou."""
        ours = select(subscription_charges).where(_charges.reference == reference)
        with self._engine.begin() as connection:
            found = connection.execute(ours).one_or_none()
            if found is None:
                return ChargeSettlement.UNKNOWN_CHARGE
            tenant_id = TenantId(found.tenant_id)
            PostgresSubscriptionRepository.lock(connection, tenant_id)
            # De novo, agora sob o lock: outro aviso pode ter acabado de registrá-la.
            row = connection.execute(ours).one()
            if row.paid_period_starts_on is not None:
                same = row.provider_reference == provider_reference
                return ChargeSettlement.ALREADY_SETTLED if same else ChargeSettlement.PAID_TWICE
            settlement = PostgresSubscriptionRepository.settle_locked(connection, tenant_id, decide)
            connection.execute(
                update(subscription_charges)
                .where(_charges.reference == reference)
                .values(
                    provider_reference=provider_reference,
                    paid_period_starts_on=settlement.payment.period.starts_on,
                )
            )
        return ChargeSettlement.SETTLED
