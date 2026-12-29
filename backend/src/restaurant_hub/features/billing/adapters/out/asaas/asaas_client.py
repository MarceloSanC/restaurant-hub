"""Cliente HTTP da API do Asaas, sobre a stdlib.

Fonte: https://docs.asaas.com (Autenticação, Chaves de API, Limites da API), lida em 2026-12-28.

- **O endereço sai da chave.** O prefixo dela diz o ambiente, então não há como mandar a chave de
  produção para outro lugar por engano de configuração.
- **Nada se repete aqui.** Sem resposta, não se sabe se a cobrança foi criada; quem tenta de novo
  consulta antes, pela nossa referência. O aviso não conferido é reenviado pelo próprio Asaas.
- **Sem redirecionamento**: o `urllib` reenviaria a chave a outro endereço.
- **Segredo e dado pessoal**: nenhuma mensagem leva corpo, cabeçalho ou URL, e a exceção original
  não é encadeada, porque a da stdlib pode citar o valor de um cabeçalho. Da recusa vai para o log
  só o código do erro; a descrição pode repetir o documento de quem paga.
"""

import http.client
import json
import logging
import re
import time
import urllib.error
import urllib.request
from collections.abc import Mapping
from decimal import Decimal
from typing import Any, Final
from urllib.parse import urlencode

from restaurant_hub.features.billing.application.errors import (
    ChargeRefusedError,
    PaymentProviderUnavailableError,
)

PRODUCTION_URL: Final = "https://api.asaas.com/v3"
SANDBOX_URL: Final = "https://api-sandbox.asaas.com/v3"
_PRODUCTION_KEY: Final = "$aact_prod_"
_SANDBOX_KEY: Final = "$aact_hmlg_"
_USER_AGENT: Final = "restaurant-hub"

_OK: Final = 200
_REFUSED: Final = 400
_CREDENTIAL: Final = frozenset({401, 403})
_NOT_FOUND: Final = 404
_CHUNK_BYTES: Final = 64 * 1024
_MAX_BODY_BYTES: Final = 2 * 1024 * 1024
_KEY: Final = re.compile(r"[\x21-\x7e]+")
_ERROR_CODE: Final = re.compile(r"[A-Za-z0-9_.\-]{1,60}")

_log = logging.getLogger(__name__)


class AsaasClient:
    """Fala HTTP com o Asaas e devolve o JSON, ou o erro do port. Não interpreta cobrança."""

    def __init__(
        self,
        api_key: str,
        *,
        read_timeout_seconds: float = 4.0,
        write_timeout_seconds: float = 20.0,
    ) -> None:
        """Os prazos: a leitura também atende o aviso, que o Asaas dá por perdido em 10 s.

        Raises:
            ValueError: chave que não é do Asaas. A mensagem não a repete.
        """
        if _KEY.fullmatch(api_key) is None or not api_key.startswith(
            (_PRODUCTION_KEY, _SANDBOX_KEY)
        ):
            raise ValueError("a chave do Asaas não tem a forma documentada")
        self._api_key = api_key
        self._base_url = PRODUCTION_URL if api_key.startswith(_PRODUCTION_KEY) else SANDBOX_URL
        self._read_timeout = read_timeout_seconds
        self._write_timeout = write_timeout_seconds
        self._opener = urllib.request.build_opener(_NoRedirect)

    def get(self, path: str, query: Mapping[str, str] | None = None) -> dict[str, Any] | None:
        """O recurso, ou `None` se o Asaas não o conhece.

        A consulta não leva nada de quem paga, então a recusa dela não é culpa dele: não se soube
        o estado, e isso é "indisponível".
        """
        suffix = f"?{urlencode(query)}" if query else ""
        try:
            return self._call("GET", path + suffix, None, self._read_timeout)
        except ChargeRefusedError:
            raise PaymentProviderUnavailableError from None

    def send(self, method: str, path: str, payload: Mapping[str, object]) -> dict[str, Any]:
        """Cria (`POST`) ou altera (`PUT`)."""
        answer = self._call(method, path, json.dumps(payload).encode(), self._write_timeout)
        if answer is None:
            raise _unavailable("não encontrou o recurso de um pedido de escrita")
        return answer

    def delete(self, path: str) -> None:
        """Remove; o que não existe já está removido.

        A recusa vira "indisponível": a cobrança mudou no meio, e olhar de novo resolve.
        """
        try:
            self._call("DELETE", path, None, self._write_timeout)
        except ChargeRefusedError:
            raise PaymentProviderUnavailableError from None

    def _call(
        self, method: str, target: str, data: bytes | None, timeout: float
    ) -> dict[str, Any] | None:
        request = urllib.request.Request(self._base_url + target, data=data, method=method)
        request.add_header("Accept", "application/json")
        request.add_header("User-Agent", _USER_AGENT)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        # `unredirected`: não acompanha a requisição a lugar nenhum.
        request.add_unredirected_header("access_token", self._api_key)

        status, body, failure = 0, b"", ""
        try:
            status, body = self._exchange(request, timeout)
        except (OSError, http.client.HTTPException, ValueError) as error:
            failure = type(error).__name__
        # Fora do `except`: assim a exceção original não vai junto nem como contexto.
        if failure:
            raise _unavailable(f"não respondeu ({failure})")
        if status == _NOT_FOUND:
            return None
        if status == _REFUSED:
            _log.warning("o Asaas recusou um pedido: %s", ", ".join(_error_codes(body)) or "?")
            raise ChargeRefusedError
        if status in _CREDENTIAL:
            raise _unavailable(f"recusou a credencial (status {status})")
        answer = _json(body) if status == _OK else None
        if not isinstance(answer, dict):
            raise _unavailable(f"respondeu fora da forma (status {status})")
        return answer

    def _exchange(self, request: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
        deadline = time.monotonic() + timeout
        try:
            with self._opener.open(request, timeout=timeout) as response:
                return response.status, _read(response, deadline)
        except urllib.error.HTTPError as error:
            with error:
                body = _read(error, deadline) if error.code == _REFUSED else b""
                return error.code, body


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args: object, **_kwargs: object) -> None:
        return None


def _read(response: Any, deadline: float) -> bytes:  # noqa: ANN401 — resposta ou `HTTPError`
    """O corpo inteiro, com teto de tamanho e de tempo total."""
    body = bytearray()
    while chunk := response.read1(_CHUNK_BYTES):
        body += chunk
        if len(body) > _MAX_BODY_BYTES or time.monotonic() > deadline:
            raise TimeoutError
    return bytes(body)


def _json(body: bytes) -> object:
    """O JSON com os números exatos; `None` se não for JSON."""
    try:
        return json.loads(body, parse_float=Decimal)
    except (ValueError, RecursionError):
        return None


def _error_codes(body: bytes) -> list[str]:
    answer = _json(body)
    errors = answer.get("errors") if isinstance(answer, dict) else None
    codes = [error.get("code") for error in errors or () if isinstance(error, dict)]
    return [code for code in codes if isinstance(code, str) and _ERROR_CODE.fullmatch(code)]


def _unavailable(reason: str) -> PaymentProviderUnavailableError:
    _log.error("o Asaas %s", reason)
    return PaymentProviderUnavailableError()
