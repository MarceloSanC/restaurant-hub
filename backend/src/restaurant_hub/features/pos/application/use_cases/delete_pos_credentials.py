"""Use case: apagar as chaves do PDV (Stage 10.3)."""

from restaurant_hub.features.pos.application.dtos.commands import DeletePosCredentialsCommand
from restaurant_hub.features.pos.application.ports.out.access_guard import (
    PERMISSION_MANAGE_POS_CONNECTION,
    AccessGuard,
)
from restaurant_hub.features.pos.application.ports.out.pos_credential_repository import (
    PosCredentialRepository,
)


class DeletePosCredentialsUseCase:
    """Apaga as chaves; a venda já gravada e as ligações das unidades ficam."""

    def __init__(self, credentials: PosCredentialRepository, guard: AccessGuard) -> None:
        self._credentials = credentials
        self._guard = guard

    def execute(self, command: DeletePosCredentialsCommand) -> None:
        """Apaga as chaves, se houver."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize_tenant(
            command.actor, PERMISSION_MANAGE_POS_CONNECTION, tenant_id=command.tenant_id
        )
        self._credentials.delete(command.tenant_id)
