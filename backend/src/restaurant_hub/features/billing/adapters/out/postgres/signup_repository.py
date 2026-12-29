"""Adapter Postgres de `SignupRepository` — L-SG1 a L-SG4 (ADRs 13.5.0001 e 13.5.0002).

**`register` é uma transação sob um lock só, de todos os cadastros** (`pg_advisory_xact_lock`).
Em `READ COMMITTED`, sem ele, dois pedidos simultâneos contariam as tentativas antes de qualquer um
gravar, e os dois passariam do limite. Um lock por origem e outro por e-mail deixariam pedidos
diferentes correrem juntos, mas a limpeza apaga linhas de todos. A rota é rara e a transação é
curta: a fila não pesa.
"""

from datetime import datetime
from typing import Final

from sqlalchemy import Connection, Engine, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from restaurant_hub.features.billing.adapters.out.postgres import mappers
from restaurant_hub.features.billing.adapters.out.postgres.tables import (
    signup_attempts,
    signups,
    subscriptions,
)
from restaurant_hub.features.billing.domain.entities.signup import Signup
from restaurant_hub.features.billing.domain.entities.subscription import Subscription
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.signup_limits import SignupLimits

# O espaço de chaves é o mesmo dos locks de escala, de estoque e de pagamento.
_LOCK_KEY: Final = "signup\x1f"


class PostgresSignupRepository:
    """Implementação PostgreSQL do port `SignupRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def register(self, signup: Signup, *, origin: str, limits: SignupLimits) -> bool:
        """L-SG1 a L-SG3: trava, limpa, conta e grava na mesma transação."""
        now = signup.accepted_at
        subjects = (
            ("origin", origin, limits.per_origin),
            ("email", signup.owner_email, limits.per_email),
        )
        with self._engine.begin() as connection:
            connection.execute(
                select(func.pg_advisory_xact_lock(func.hashtextextended(_LOCK_KEY, 0)))
            )
            connection.execute(
                delete(signup_attempts).where(signup_attempts.c.attempted_at <= now - limits.window)
            )
            connection.execute(
                delete(signups).where(signups.c.confirmed_at.is_(None), signups.c.expires_at <= now)
            )
            # O que sobrou da limpeza é a janela.
            if any(
                self._attempts(connection, kind, subject) >= limit
                for kind, subject, limit in subjects
            ):
                return False
            connection.execute(
                signup_attempts.insert(),
                [
                    {"kind": kind, "subject": subject, "attempted_at": now}
                    for kind, subject, _ in subjects
                ],
            )
            connection.execute(signups.insert().values(mappers.signup_to_row(signup)))
        return True

    def find_by_fingerprint(self, fingerprint: str) -> Signup | None:
        """Sem filtro de prazo, como o port pede."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(signups).where(signups.c.link_fingerprint == fingerprint)
            ).one_or_none()
        return None if row is None else mappers.row_to_signup(row)

    def confirm(self, tenant_id: TenantId, confirmed_at: datetime, trial: Subscription) -> bool:
        """L-SG4. Só o prazo do teste é regravado na repetição."""
        with self._engine.begin() as connection:
            confirmed = connection.execute(
                update(signups)
                .where(signups.c.tenant_id == tenant_id)
                .values(confirmed_at=confirmed_at)
            )
            if confirmed.rowcount != 1:
                return False
            connection.execute(
                insert(subscriptions)
                .values(mappers.subscription_to_row(trial))
                .on_conflict_do_update(
                    constraint=subscriptions.primary_key,
                    set_={"trial_ends_on": trial.trial_ends_on},
                )
            )
        return True

    @staticmethod
    def _attempts(connection: Connection, kind: str, subject: str) -> int:
        return connection.execute(
            select(func.count())
            .select_from(signup_attempts)
            .where(signup_attempts.c.kind == kind, signup_attempts.c.subject == subject)
        ).scalar_one()
