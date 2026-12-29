"""Fake in-memory do `SignupRepository`, sob as mesmas leis L-SG* do adapter Postgres."""

import dataclasses
from datetime import datetime

from restaurant_hub.features.billing.application.ports.out.signup_repository import (
    SignupRepository,
)
from restaurant_hub.features.billing.domain.entities.signup import Signup
from restaurant_hub.features.billing.domain.entities.subscription import Subscription
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.signup_limits import SignupLimits
from tests.fakes.features.billing.in_memory_subscription_repository import (
    InMemorySubscriptionRepository,
)


class InMemorySignupRepository:
    """Os cadastros por restaurante e as tentativas numa lista; os testes vão ao outro fake."""

    def __init__(self, subscriptions: InMemorySubscriptionRepository | None = None) -> None:
        self.signups: dict[TenantId, Signup] = {}
        self.attempts: list[tuple[str, str, datetime]] = []
        self.subscriptions = subscriptions or InMemorySubscriptionRepository()
        self.calls: list[str] = []

    def register(self, signup: Signup, *, origin: str, limits: SignupLimits) -> bool:
        self.calls.append("register")
        now = signup.accepted_at
        self.attempts = [a for a in self.attempts if a[2] > now - limits.window]
        self.signups = {
            tenant_id: stored
            for tenant_id, stored in self.signups.items()
            if stored.confirmed_at is not None or stored.expires_at > now
        }
        seen = [(kind, subject) for kind, subject, _ in self.attempts]
        by_origin, by_email = ("origin", origin), ("email", signup.owner_email)
        if seen.count(by_origin) >= limits.per_origin or seen.count(by_email) >= limits.per_email:
            return False
        self.attempts += [(*by_origin, now), (*by_email, now)]
        self.signups[signup.tenant_id] = signup
        return True

    def find_by_fingerprint(self, fingerprint: str) -> Signup | None:
        self.calls.append("find_by_fingerprint")
        found = [s for s in self.signups.values() if s.link_fingerprint == fingerprint]
        return found[0] if found else None

    def confirm(self, tenant_id: TenantId, confirmed_at: datetime, trial: Subscription) -> bool:
        self.calls.append("confirm")
        if tenant_id not in self.signups:
            return False
        self.signups[tenant_id] = dataclasses.replace(
            self.signups[tenant_id], confirmed_at=confirmed_at
        )
        stored = self.subscriptions.subscriptions.get(tenant_id, trial)
        self.subscriptions.seed(dataclasses.replace(stored, trial_ends_on=trial.trial_ends_on))
        return True


_conforms: SignupRepository = InMemorySignupRepository()
