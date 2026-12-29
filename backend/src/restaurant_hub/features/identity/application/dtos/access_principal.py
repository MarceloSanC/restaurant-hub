"""O ator que identity emite para outro bounded context, e a marca de que foi ela quem emitiu.

**Só identity emite ator** (issue #75, ADR 0.0.0037). Outro BC trata o ator como opaco e o
devolve à fachada de acesso; a fachada recusa o que não saiu daqui. São duas as emissões:

- `issue_user_principal`: o usuário de um token já verificado, pelo guard da borda HTTP;
- `issue_system_principal`: o ator de sistema de um comando sem usuário, pelo use case
  `issue_system_actor`. A borda HTTP não a alcança.

O contrato `identity-principal-issuers` do import-linter diz quem importa este módulo. Os outros
BCs veem só o tipo, re-exportado por `identity.application.facade`.

**O que a marca garante.** `issued_by_identity` não é parâmetro do construtor: um
`AccessPrincipal(...)` montado à mão nasce sem ela, e `dataclasses.replace` não a copia, então
trocar o tenant de um ator emitido também a perde. Ela não resiste a código do próprio processo
que escreva o atributo de propósito: esse código já alcança o banco. O alvo é o driver que monta
um ator por engano ou por atalho.
"""

from dataclasses import dataclass, field

from restaurant_hub.features.identity.domain.value_objects.system_purpose import SystemPurpose


@dataclass(frozen=True)
class AccessPrincipal:
    """Quem age, em primitivos (issue #47): um usuário autenticado ou um ator de sistema.

    É o que o adapter HTTP de identity publica para outro BC depois de verificar
    o Bearer (`IdentityGuard.authenticate_principal`), e o que volta à fachada em
    `IdentityAccessFacade.authorize`. Leva só o que a decisão de acesso de um consumidor
    usa: o sujeito, que identity reconsulta no banco, e o tenant do token, que resolve
    o alvo omitido (ADR 0.0.0005, cláusula 3).

    Attributes:
        user_id: o sujeito do token aceito; num ator de sistema, `system:<finalidade>`, que
            não é conta e serve de autor nos registros que o comando grava.
        tenant_id: o tenant do token; `None` para `platform_admin`. Num ator de sistema, o
            único restaurante em que ele age.
        acting_tenant_id: o restaurante em que o `platform_admin` age como dono
            (sessão de acesso, ADR 0.0.0029); `None` numa sessão normal. Igual a
            `tenant_id` quando presente.
        system_purpose: a finalidade do ator de sistema (`SystemPurpose.value`); `None` para
            usuário.
        issued_by_identity: a marca da emissão. Fora do construtor, da igualdade e do `repr`.
    """

    user_id: str
    tenant_id: str | None
    acting_tenant_id: str | None = None
    system_purpose: str | None = None
    issued_by_identity: bool = field(default=False, init=False, repr=False, compare=False)


def issue_user_principal(
    *, user_id: str, tenant_id: str | None, acting_tenant_id: str | None
) -> AccessPrincipal:
    """O ator de um token **já verificado** por quem chama."""
    return _mark_issued(
        AccessPrincipal(user_id=user_id, tenant_id=tenant_id, acting_tenant_id=acting_tenant_id)
    )


def issue_system_principal(*, purpose: SystemPurpose, tenant_id: str) -> AccessPrincipal:
    """O ator de sistema de uma finalidade, preso a um restaurante."""
    return _mark_issued(
        AccessPrincipal(
            user_id=f"system:{purpose.value}", tenant_id=tenant_id, system_purpose=purpose.value
        )
    )


def is_issued(actor: object) -> bool:
    """True só para o ator que uma das duas emissões acima devolveu, sem alteração."""
    return isinstance(actor, AccessPrincipal) and actor.issued_by_identity


def _mark_issued(principal: AccessPrincipal) -> AccessPrincipal:
    # `frozen` recusa a atribuição comum; é o único escritor da marca.
    object.__setattr__(principal, "issued_by_identity", True)
    return principal
