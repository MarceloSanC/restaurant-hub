"""O aviso de pagamento do Asaas na borda: autenticar, ler e nada mais (ADR 13.3.0002).

O corpo é entrada hostil até prova em contrário, e mesmo autenticado só serve para dizer **qual**
cobrança olhar. A ordem é a defesa: o token antes de ler um byte do corpo, o tamanho antes do JSON,
e do JSON só o `payment.id`.
"""

import hashlib
import hmac
import json
import re
from typing import Final, Never

from fastapi import HTTPException, Request

HTTP_FORBIDDEN: Final = 403
HTTP_BAD_REQUEST: Final = 400
HTTP_TOO_LARGE: Final = 413

NOTICE_TOKEN_HEADER: Final = "asaas-access-token"
MAX_NOTICE_BYTES: Final = 256 * 1024

# A forma que o Asaas documenta para o token do webhook: de 32 a 255 caracteres, sem espaço.
_TOKEN: Final = re.compile(r"[\x21-\x7e]{32,255}")
_API_KEY_PREFIX: Final = "$aact_"


class NoticeAuthenticator:
    """Confere o token do aviso em tempo constante e guarda só o resumo dele."""

    def __init__(self, token: str) -> None:
        """Token fora da forma, ou que é uma chave de API, impede o boot.

        Raises:
            ValueError: a mensagem não repete o token.
        """
        if _TOKEN.fullmatch(token) is None or token.startswith(_API_KEY_PREFIX):
            raise ValueError(
                "o token do aviso de pagamento precisa de 32 a 255 caracteres, sem espaço, e não "
                "pode ser uma chave de API"
            )
        self._digest = _digest(token)

    def accepts(self, presented: str | None) -> bool:
        """O cabeçalho ausente é recusado pelo mesmo caminho do errado."""
        return hmac.compare_digest(_digest(presented or ""), self._digest)


def _digest(value: str) -> bytes:
    return hashlib.sha256(value.encode("utf-8", "surrogateescape")).digest()


async def read_notice(request: Request, authenticator: NoticeAuthenticator) -> str | None:
    """A referência da cobrança avisada, ou `None` se o aviso não é de cobrança.

    Raises:
        HTTPException: token errado (403), corpo grande demais (413) ou que não é JSON (400).
    """
    if not authenticator.accepts(request.headers.get(NOTICE_TOKEN_HEADER)):
        _refuse(HTTP_FORBIDDEN, "acesso negado")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_NOTICE_BYTES:
            _refuse(HTTP_TOO_LARGE, "aviso grande demais")
    try:
        notice = json.loads(bytes(body))
    except (ValueError, RecursionError):
        _refuse(HTTP_BAD_REQUEST, "aviso fora da forma")
    payment = notice.get("payment") if isinstance(notice, dict) else None
    reference = payment.get("id") if isinstance(payment, dict) else None
    return reference if isinstance(reference, str) else None


def _refuse(status: int, detail: str) -> Never:
    raise HTTPException(status_code=status, detail=detail)
