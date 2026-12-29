"""Exceções de domínio do bounded context identity.

Todas herdam de `IdentityError`, que por sua vez herda de `DomainError`
(`shared/domain`): cada uma nomeia uma regra do domínio violada (ADR 3.9.0001). Aqui
garante-se apenas a hierarquia e a mensagem; nenhuma exceção carrega estado além do
texto. O que cada uma vira para quem chamou é decidido pelo adapter de entrada.
"""

from typing import Final

from restaurant_hub.shared.domain.exceptions.base import DomainError

_ECHOED_EMAIL: Final = 254


class IdentityError(DomainError):
    """Erro de negócio do bounded context identity."""


class InvalidEmailError(IdentityError):
    """E-mail com formato inválido (ver `Email`)."""

    def __init__(self, value: str) -> None:
        # O texto vem de quem pede e volta na resposta: só o começo dele.
        super().__init__(f"e-mail inválido: {value[:_ECHOED_EMAIL]!r}")


class InvalidPasswordError(IdentityError):
    """Senha nova fora da regra (ver `NewPassword`). A mensagem nunca traz a senha."""


class InvalidIdentifierError(IdentityError):
    """Identificador de entidade vazio, ou com o byte NUL quando chega pela fachada de acesso.

    Entidade sem identidade é entidade inválida. Importa em especial para o
    `tenant_id`: um identificador vazio criaria um balde de falso isolamento, no
    qual usuários e unidades "sem tenant" se enxergariam. O NUL é o que o driver do
    Postgres recusa com um erro cru (ADR 3.6.0002; ADR 0.0.0037 §Decision 5).
    """

    def __init__(self, entity: str) -> None:
        super().__init__(f"identificador de {entity} não pode ser vazio")


class InvalidNameError(IdentityError):
    """Nome vazio, longo demais ou com caractere que o banco não guarda, numa entidade do BC.

    É erro de negócio, não `ValueError`: um `ValueError` cru não é erro do BC, e
    nenhuma borda saberia classificá-lo — chegaria a quem chamou como falha do
    servidor, não como recusa do conteúdo enviado.
    """

    def __init__(
        self, entity: str, *, reason: str = "não pode ser vazio nem ter caractere inválido"
    ) -> None:
        super().__init__(f"nome de {entity} {reason}")


class InvalidTimezoneError(IdentityError):
    """Fuso da unidade que não é chave IANA conhecida (ver `Unit`, ADR 4.1.0005).

    A chave recusada vai na mensagem, como em `InvalidEmailError`: é o conteúdo
    que quem chamou enviou, não dado de outro tenant.
    """

    def __init__(self, value: str) -> None:
        super().__init__(f"fuso horário inválido: {value!r} não é chave IANA conhecida")


class InvalidRoleError(IdentityError):
    """Papel desconhecido — fora do conjunto fechado de `Role`."""

    def __init__(self, value: str) -> None:
        super().__init__(f"papel inválido: {value!r}")


class MissingTenantError(IdentityError):
    """Usuário de papel de restaurante criado sem `tenant_id` (invariante 1)."""

    def __init__(self, role: str) -> None:
        super().__init__(f"usuário de papel {role!r} exige tenant_id")


class PlatformAdminTenantError(IdentityError):
    """`platform_admin` não pertence a tenant algum (invariante 2, ADR 2.1.0002)."""

    def __init__(self) -> None:
        super().__init__("platform_admin não pode pertencer a um tenant")


class PlatformAdminMembershipError(IdentityError):
    """`platform_admin` não é escopado por unidade — não recebe vínculo."""

    def __init__(self) -> None:
        super().__init__("platform_admin não pode ser vinculado a uma unidade")


class CrossTenantError(IdentityError):
    """Tentativa de vincular recursos de tenants distintos (invariante 3)."""

    def __init__(self, user_tenant: str | None, unit_tenant: str) -> None:
        super().__init__(
            f"isolamento de tenant violado: usuário do tenant {user_tenant!r} "
            f"e unidade do tenant {unit_tenant!r}"
        )


class UnknownModuleError(IdentityError):
    """Módulo fora do conjunto fechado de `ProductModule` (Stage 13.6)."""

    def __init__(self, value: str) -> None:
        super().__init__(f"módulo desconhecido: {value!r}")


class MissingModuleError(IdentityError):
    """A escolha de módulos não diz se um dos módulos fica ligado (Stage 13.6)."""

    def __init__(self, module: str) -> None:
        super().__init__(f"falta dizer se o módulo {module!r} fica ligado")


class RequiredModuleError(IdentityError):
    """A escolha desliga um módulo que não se desliga (Stage 13.6, ADR 13.6.0001)."""

    def __init__(self, module: str) -> None:
        super().__init__(f"o módulo {module!r} não pode ser desligado")
