"""Cliente HTTP da API pública do Eyemobile, sobre a stdlib.

Fonte: https://docs.eyemobile.com.br/docs.json, versão 1.10.0. Só usa rotas de leitura (`GET`).

- **Repetição** só para o que é passageiro: rede, tempo esgotado, 408, 429 e 5xx. Chave recusada
  não se repete.
- **Prazo da operação**: `start` abre uma, e todas as páginas dela dividem o mesmo prazo.
- **Limite de requisições**: a especificação não declara nenhum. Um 429 espera o que
  `Retry-After` pedir, até `max_wait_seconds`; além disso, a operação termina como "ocupado".
- **Sem redirecionamento**: o `urllib` reenviaria as chaves a outro endereço.
- **Segredo e dado pessoal**: nenhuma mensagem leva corpo, cabeçalho ou URL, e a exceção original
  não é encadeada, porque a da stdlib pode citar o valor de um cabeçalho.
"""

import http.client
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator, Mapping
from decimal import Decimal
from typing import Any, Final, Never
from urllib.parse import quote, urlencode, urlsplit

from restaurant_hub.features.pos.application.errors import (
    SalesFeedBusyError,
    SalesFeedCredentialsRefusedError,
    SalesFeedUnavailableError,
    SalesFeedUnexpectedAnswerError,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials

EYEMOBILE_BASE_URL: Final = "https://api.eyemobile.com.br/v1"

PAGE_LIMIT: Final = 100  # especificação: `limit` de 1 a 100
MAX_PAGES: Final = 200

_OK: Final = 200
_REFUSED: Final = frozenset({401, 403})
_TOO_MANY: Final = 429
_TRANSIENT: Final = frozenset({408, _TOO_MANY})
_SERVER_ERROR: Final = 500
_LOOPBACK: Final = frozenset({"127.0.0.1", "::1", "localhost"})
_CHUNK_BYTES: Final = 64 * 1024

type Record = dict[str, Any]


class _Transient(Exception):
    """Falha que outra tentativa pode resolver. Interna: nunca sai deste módulo."""

    def __init__(self, reason: str, *, busy: bool = False, wait: float | None = None) -> None:
        super().__init__(reason)
        self.busy = busy
        self.wait = wait


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args: object, **_kwargs: object) -> None:
        return None


class EyemobileClient:
    """Abre operações contra a API. Não interpreta venda."""

    def __init__(  # noqa: PLR0913 — limites de rede, todos com default
        self,
        *,
        base_url: str = EYEMOBILE_BASE_URL,
        timeout_seconds: float = 20.0,
        operation_seconds: float = 50.0,
        attempts: int = 3,
        backoff_seconds: float = 1.0,
        max_wait_seconds: float = 10.0,
        max_body_bytes: int = 32 * 1024 * 1024,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        address = urlsplit(base_url)
        local = address.scheme == "http" and address.hostname in _LOOPBACK
        if address.scheme != "https" and not local:
            raise ValueError("o endereço do Eyemobile precisa ser https")
        if attempts < 1:
            raise ValueError("é preciso ao menos uma tentativa")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout_seconds
        self.operation_seconds = operation_seconds
        self.attempts = attempts
        self.backoff = backoff_seconds
        self.max_wait = max_wait_seconds
        self.max_body = max_body_bytes
        self.sleep = sleep
        self.opener = urllib.request.build_opener(_NoRedirect)

    def start(self, credentials: PosCredentials) -> "EyemobileOperation":
        """Começa uma operação, e com ela o prazo."""
        return EyemobileOperation(self, credentials)


class EyemobileOperation:
    """As leituras de uma operação, com as chaves de um restaurante e um prazo só."""

    def __init__(self, client: EyemobileClient, credentials: PosCredentials) -> None:
        self._client = client
        self._headers = {
            "Accept": "application/json",
            "X-EYEMOBILE-ACCESS-KEY": credentials.access_key,
            "X-EYEMOBILE-SECRET-KEY": credentials.secret_key,
        }
        self._deadline = time.monotonic() + client.operation_seconds

    def exists(self, what: str, path: str, identifier: str, missing: frozenset[int]) -> bool:
        """Se `path/identifier` responde; um status de `missing` quer dizer que não existe."""
        status, body = self._call(what, f"{path}/{quote(identifier, safe='')}")
        if status in missing:
            return False
        self._json_object(what, status, body)
        return True

    def records(
        self, what: str, path: str, query: Mapping[str, str] | None = None
    ) -> Iterator[Record]:
        """Todos os registros de uma coleção, página a página, na ordem em que vêm."""
        for page in range(MAX_PAGES):
            parameters = {
                **(query or {}),
                "limit": str(PAGE_LIMIT),
                "offset": str(page * PAGE_LIMIT),
            }
            status, body = self._call(what, f"{path}?{urlencode(parameters)}")
            answer = self._json_object(what, status, body)
            data, has_more = answer.get("data"), answer.get("has_more")
            if (
                not isinstance(data, list)
                or not all(isinstance(item, dict) for item in data)
                or not isinstance(has_more, bool)
            ):
                raise SalesFeedUnexpectedAnswerError(f"o Eyemobile devolveu {what} em outra forma")
            yield from data
            if not has_more:
                return
            # A posição seguinte conta páginas cheias: depois de uma curta, pularia registros.
            if len(data) != PAGE_LIMIT:
                raise SalesFeedUnexpectedAnswerError(f"o Eyemobile devolveu {what} com falhas")
        raise SalesFeedUnexpectedAnswerError(f"o Eyemobile devolveu {what} sem fim")

    @staticmethod
    def _json_object(what: str, status: int, body: bytes | None) -> Record:
        if body is None:
            raise SalesFeedUnexpectedAnswerError(
                f"o Eyemobile não aceitou o pedido para {what} (status {status})"
            )
        try:
            # `Decimal`: o dinheiro não passa por ponto flutuante do nosso lado.
            answer = json.loads(body, parse_float=Decimal, parse_constant=_refuse_constant)
        except (ValueError, RecursionError):
            answer = None
        if not isinstance(answer, dict):
            raise SalesFeedUnexpectedAnswerError(f"o Eyemobile respondeu {what} sem o JSON")
        return answer

    def _call(self, what: str, path: str) -> tuple[int, bytes | None]:
        """O status e, só no 200, o corpo."""
        request = urllib.request.Request(self._client.base_url + path, headers=self._headers)
        attempt = 0
        while True:
            failure: _Transient
            try:
                status, body = self._attempt(request)
                break
            except _Transient as error:
                failure = error
            wait = max(failure.wait or 0.0, self._client.backoff * 2**attempt)
            attempt += 1
            if attempt == self._client.attempts or wait > min(
                self._client.max_wait, self._remaining()
            ):
                self._give_up(what, failure)
            self._client.sleep(wait)
        if status in _REFUSED:
            raise SalesFeedCredentialsRefusedError(
                "o Eyemobile recusou as chaves; confira-as com o suporte deles"
            )
        return status, body

    @staticmethod
    def _give_up(what: str, failure: _Transient) -> Never:
        if failure.busy:
            raise SalesFeedBusyError(
                "o Eyemobile pediu para esperar; tente de novo em alguns minutos"
            )
        raise SalesFeedUnavailableError(f"o Eyemobile não entregou {what}: {failure}")

    def _remaining(self) -> float:
        return self._deadline - time.monotonic()

    def _attempt(self, request: urllib.request.Request) -> tuple[int, bytes | None]:
        remaining = self._remaining()
        if remaining <= 0:
            raise _Transient("o tempo da operação acabou")
        timeout = min(self._client.timeout, remaining)
        deadline = time.monotonic() + timeout
        try:
            with self._client.opener.open(request, timeout=timeout) as response:
                if response.status != _OK:
                    return response.status, None
                return _OK, self._read(response, deadline)
        except urllib.error.HTTPError as error:
            status = error.code
            retry_after = error.headers.get("Retry-After")
            error.close()
            if status not in _TRANSIENT and status < _SERVER_ERROR:
                return status, None
            failure = _Transient(
                f"status {status}", busy=status == _TOO_MANY, wait=_seconds(retry_after)
            )
        except (OSError, http.client.HTTPException) as error:
            failure = _Transient(type(error).__name__)
        # Fora do `except`: assim a exceção original não vai junto nem como contexto.
        raise failure

    def _read(self, response: http.client.HTTPResponse, deadline: float) -> bytes:
        """O corpo inteiro, com teto de tamanho e de tempo total."""
        body = bytearray()
        while chunk := response.read1(_CHUNK_BYTES):
            body += chunk
            if len(body) > self._client.max_body:
                raise SalesFeedUnexpectedAnswerError("a resposta do Eyemobile passou do limite")
            if time.monotonic() > deadline:
                raise TimeoutError
        if response.length:  # a conexão caiu antes do `Content-Length`
            raise http.client.IncompleteRead(b"")
        return bytes(body)


def _seconds(retry_after: str | None) -> float | None:
    """`Retry-After` em segundos; a forma de data é ignorada, e vale a espera normal."""
    if retry_after is None or not (retry_after.isascii() and retry_after.isdigit()):
        return None
    return float(retry_after)


def _refuse_constant(_name: str) -> Never:
    raise ValueError("NaN e Infinity não são JSON")
