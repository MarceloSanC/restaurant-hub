"""Use case: gravar as chaves do PDV (Stage 10.3)."""

from restaurant_hub.features.pos.application.dtos.commands import SavePosCredentialsCommand
from restaurant_hub.features.pos.application.ports.out.access_guard import (
    PERMISSION_MANAGE_POS_CONNECTION,
    AccessGuard,
)
from restaurant_hub.features.pos.application.ports.out.pos_credential_repository import (
    PosCredentialRepository,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from restaurant_hub.shared.application.ports.out.clock import Clock


class SavePosCredentialsUseCase:
    """Grava o par de chaves no lugar do anterior."""

    def __init__(
        self, credentials: PosCredentialRepository, clock: Clock, guard: AccessGuard
    ) -> None:
        self._credentials = credentials
        self._clock = clock
        self._guard = guard

    def execute(self, command: SavePosCredentialsCommand) -> None:
        """Grava as chaves, sem os espaços que vêm junto ao colar.

        Não confere as chaves com o PDV: listar as lojas, o passo seguinte, já o faz.

        Raises:
            InvalidPosCredentialsError: uma das chaves não tem a forma de uma chave.
            CredentialEncryptionNotConfiguredError: o servidor não pode cifrar; nada foi gravado.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize_tenant(
            command.actor, PERMISSION_MANAGE_POS_CONNECTION, tenant_id=command.tenant_id
        )
        self._credentials.save(
            command.tenant_id,
            PosCredentials(command.access_key.strip(), command.secret_key.strip()),
            saved_by=scope.user_id,
            saved_at=self._clock.now(),
        )
