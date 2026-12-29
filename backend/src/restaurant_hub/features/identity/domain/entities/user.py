"""Entidade User — conta de acesso, raiz de agregado.

Amarra os **dois eixos de acesso** (concept §3, §5), que são ortogonais:

- **RBAC** — o papel fixo define o conjunto de permissões (`has_permission`).
- **Visibilidade de unidade** — `owner` e `platform_admin` ignoram o vínculo e
  enxergam todo o seu escopo; `manager`/`hr`/`employee` só enxergam as unidades a
  que estão vinculados por `UnitMembership`.

Invariante de tenancy (ADR 2.1.0002): `tenant_id` é `None` **se e somente se** o
papel for `platform_admin` — acesso de plataforma vive fora de qualquer tenant.

A entidade é **imutável** (`frozen`): a invariante vale para o `User`, não só para
o instante da construção. Sem isso, `user.role = PLATFORM_ADMIN` levaria a entidade
a um estado inválido e furaria o isolamento — e a reidratação por mapper (Stage 2.3)
seria exatamente esse caminho. Mudança de estado se faz por `dataclasses.replace`,
que reexecuta `__post_init__` e revalida.

Igualdade por **identidade**.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace

from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.exceptions.errors import (
    CrossTenantError,
    InvalidIdentifierError,
    MissingTenantError,
    PlatformAdminMembershipError,
    PlatformAdminTenantError,
)
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.person_name import PersonName
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.features.identity.domain.value_objects.unit_membership import (
    UnitMembership,
)

# Papéis que enxergam todo o seu escopo, ignorando o vínculo por unidade.
_UNIT_SCOPE_BYPASS_ROLES = frozenset({Role.OWNER, Role.PLATFORM_ADMIN})


@dataclass(frozen=True, eq=False)
class User:
    """Conta de acesso de uma pessoa.

    Attributes:
        id: identidade do usuário.
        email: e-mail de login (a unicidade global é garantida na persistência, 2.3).
        role: papel fixo de acesso.
        tenant_id: restaurante a que pertence; `None` apenas para `platform_admin`.
        is_active: falso na conta desativada (issue #259, ADR 0.0.0036): ela não entra,
            não renova sessão e não age, e guarda papel e vínculos para a reativação.
            Ortogonal a "pendente" (convite em aberto), que não é estado da entidade.
        name: o nome da pessoa, ou `None` na conta que não o tem (issue #437, ADR 0.0.0039).
            Nenhuma regra de acesso o lê, e a desativação o guarda.
    """

    id: UserId
    email: Email
    role: Role
    tenant_id: RestaurantId | None
    is_active: bool = True
    name: PersonName | None = None

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise InvalidIdentifierError("usuário")
        if self.role is Role.PLATFORM_ADMIN and self.tenant_id is not None:
            raise PlatformAdminTenantError()
        # Tenant em branco é *ausência* de tenant: aceitá-lo criaria um balde de
        # falso isolamento onde todos os "sem tenant" se enxergariam.
        if self.role is not Role.PLATFORM_ADMIN and not (self.tenant_id or "").strip():
            raise MissingTenantError(self.role.value)

    def has_permission(self, permission: Permission) -> bool:
        """True se o papel do usuário concede a permissão."""
        return permission in self.role.permissions

    def bypasses_unit_scope(self) -> bool:
        """True para os papéis que ignoram o vínculo por unidade."""
        return self.role in _UNIT_SCOPE_BYPASS_ROLES

    def link_to_unit(self, unit: Unit) -> UnitMembership:
        """Cria o vínculo com uma unidade, impondo o isolamento de tenant.

        Raises:
            PlatformAdminMembershipError: `platform_admin` não é escopado por unidade.
            CrossTenantError: a unidade pertence a outro tenant.
        """
        if self.role is Role.PLATFORM_ADMIN:
            raise PlatformAdminMembershipError()
        if self.tenant_id != unit.tenant_id:
            raise CrossTenantError(self.tenant_id, unit.tenant_id)
        return UnitMembership(user_id=self.id, unit_id=unit.id)

    def can_view_unit(self, unit: Unit, memberships: Iterable[UnitMembership]) -> bool:
        """True se o usuário enxerga a unidade, dados os seus vínculos.

        A **ordem** das checagens é parte da invariante: o `platform_admin` é
        resolvido antes de qualquer comparação de tenant, porque não tem
        `tenant_id`. O vínculo precisa casar usuário **e** unidade — vínculo de
        outro usuário não concede visibilidade.
        """
        if self.role is Role.PLATFORM_ADMIN:
            return True
        if self.tenant_id != unit.tenant_id:
            return False
        if self.bypasses_unit_scope():
            return True
        return any(
            membership.user_id == self.id and membership.unit_id == unit.id
            for membership in memberships
        )

    def can_view_account(
        self,
        account: "User",
        own_memberships: Iterable[UnitMembership],
        account_memberships: Iterable[UnitMembership],
    ) -> bool:
        """True se este usuário vê a **conta** `account` na listagem do restaurante (issue #328).

        O dono vê todas as contas do seu tenant; quem é escopado por unidade, a própria conta
        e as que têm vínculo com alguma unidade sua. Conta de outro tenant, ou sem tenant,
        ninguém vê. Como em `can_view_unit`, cada vínculo é casado com o seu dono: um
        repositório permissivo não concede visibilidade.
        """
        if self.tenant_id is None or self.tenant_id != account.tenant_id:
            return False
        if self.bypasses_unit_scope() or self.id == account.id:
            return True
        return not self._own_unit_ids(own_memberships).isdisjoint(
            account._own_unit_ids(account_memberships)
        )

    def change_role(self, role: Role) -> "User":
        """A mesma conta com outro papel, revalidada (`platform_admin` não cabe num tenant)."""
        return replace(self, role=role)

    def change_email(self, email: Email) -> "User":
        """A mesma conta com outro e-mail de login. Quem pode, e quando, é do use case."""
        return replace(self, email=email)

    def deactivate(self) -> "User":
        """A mesma conta, desativada. Papel e vínculos ficam."""
        return replace(self, is_active=False)

    def reactivate(self) -> "User":
        """A mesma conta, de volta ao acesso que tinha."""
        return replace(self, is_active=True)

    def loses_access(
        self,
        changed: "User",
        memberships: Iterable[UnitMembership],
        changed_memberships: Iterable[UnitMembership],
    ) -> bool:
        """True se `changed` (esta conta depois da mudança) alcança **menos** que antes.

        Perde acesso quem perde uma permissão (eixo A) ou uma unidade (eixo B). Trocar uma
        unidade por outra é perda, mesmo com a contagem igual. Deixar de ser dono já é perda
        de permissão, então o alcance dele (todas as unidades) não precisa de caso próprio.
        """
        if self.role.permissions - changed.role.permissions:
            return True
        if changed.bypasses_unit_scope():
            return False
        return bool(self._own_unit_ids(memberships) - changed._own_unit_ids(changed_memberships))

    def _own_unit_ids(self, memberships: Iterable[UnitMembership]) -> frozenset[UnitId]:
        return frozenset(m.unit_id for m in memberships if m.user_id == self.id)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, User):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
