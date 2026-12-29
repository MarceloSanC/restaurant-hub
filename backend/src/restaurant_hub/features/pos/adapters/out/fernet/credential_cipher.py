"""A cifra das chaves do PDV no banco (ADR 10.3.0001).

`Fernet` já confere a autenticidade do que abre, mas não tem dado associado. Por isso o restaurante
vai **dentro** do conteúdo cifrado e é conferido ao abrir: uma linha copiada para outro restaurante
não abre.

Cada chave do servidor tem um id, gravado ao lado do que ela cifrou. A primeira cifra; todas abrem.
Nenhuma mensagem daqui traz chave, conteúdo ou a exceção original.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Final

from cryptography.fernet import Fernet, InvalidToken

from restaurant_hub.features.pos.application.errors import (
    CredentialEncryptionNotConfiguredError,
    CredentialUnreadableError,
)
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials

SETTING_NAME: Final = "POS_CREDENTIAL_KEYS"

_KEY_ID: Final = re.compile(r"[A-Za-z0-9._-]{1,40}")


@dataclass(frozen=True)
class SealedCredentials:
    """O par de chaves cifrado, e o id da chave do servidor que o abre."""

    key_id: str
    token: str = field(repr=False)


class CredentialCipher:
    """Cifra e abre as chaves do PDV com as chaves do servidor."""

    def __init__(self, keys: str) -> None:
        """Lê `id:chave,id:chave`; vazio é "não configurado".

        Raises:
            ValueError: item fora da forma, id repetido ou chave que não é do Fernet. Diz a posição,
                e não o valor.
        """
        self._keys: dict[str, Fernet] = {}
        items = [item.strip() for item in keys.split(",")] if keys.strip() else []
        for position, item in enumerate(items, start=1):
            key_id, _, key = item.partition(":")
            if not _KEY_ID.fullmatch(key_id) or key_id in self._keys:
                raise ValueError(f"{SETTING_NAME}: o id do item {position} é inválido ou repetido")
            try:
                self._keys[key_id] = Fernet(key.strip())
            except ValueError:
                valid = False
            else:
                valid = True
            if not valid:
                raise ValueError(f"{SETTING_NAME}: a chave do item {position} é inválida")

    def seal(self, tenant_id: TenantId, credentials: PosCredentials) -> SealedCredentials:
        """Cifra com a primeira chave.

        Raises:
            CredentialEncryptionNotConfiguredError: o servidor não tem chave.
        """
        self._require_keys()
        key_id, fernet = next(iter(self._keys.items()))
        content = json.dumps([tenant_id, credentials.access_key, credentials.secret_key])
        return SealedCredentials(key_id, fernet.encrypt(content.encode()).decode("ascii"))

    def open(self, tenant_id: TenantId, sealed: SealedCredentials) -> PosCredentials:
        """Abre o que `seal` cifrou para este restaurante.

        Raises:
            CredentialEncryptionNotConfiguredError: o servidor não tem chave nenhuma.
            CredentialUnreadableError: a chave saiu do servidor, o conteúdo foi alterado, ou é de
                outro restaurante.
        """
        self._require_keys()
        fernet = self._keys.get(sealed.key_id)
        content: bytes | None = None
        if fernet is not None:
            try:
                content = fernet.decrypt(sealed.token.encode())
            except InvalidToken:
                content = None
        if content is None:
            raise CredentialUnreadableError
        owner, access_key, secret_key = json.loads(content)
        if owner != tenant_id:
            raise CredentialUnreadableError
        return PosCredentials(access_key, secret_key)

    def _require_keys(self) -> None:
        if not self._keys:
            raise CredentialEncryptionNotConfiguredError
