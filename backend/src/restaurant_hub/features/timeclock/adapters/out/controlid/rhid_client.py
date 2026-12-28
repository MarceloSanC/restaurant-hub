"""Cliente HTTP da API de nuvem do RHiD (Control iD), sobre a stdlib.

Fonte: Swagger do RHiD, versão 0.0.1 (https://www.rhid.com.br/v2/swagger.svc/swagger.json).
Usa quatro rotas, todas de leitura: `POST /login`, `GET /person`, `GET /device` e o
download do AFD 671.

- **Repetição** só para o que é passageiro: rede, tempo esgotado, 408, 429 e 5xx. Recusa
  não se repete, para não travar a conta.
- **Sem redirecionamento**: o `urllib` reenviaria a requisição a outro endereço.
- **Segredo**: nenhuma mensagem de erro leva corpo, cabeçalho ou URL, e a exceção original
  não é encadeada, porque a da stdlib pode citar o valor de um cabeçalho.
- **Sem cache de token**: a duração dele não é documentada (`attendance.md` §8, V7). Cada
  operação do adapter faz o seu login.
"""

import http.client
import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from urllib.parse import urlencode, urlsplit

from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    TimeRecordSourceCredentialsRefusedError,
    TimeRecordSourceUnavailableError,
    TimeRecordSourceUnexpectedAnswerError,
)

RHID_BASE_URL = "https://www.rhid.com.br/v2/api.svc"

_OK = 200
_REFUSED = frozenset({401, 403})
_LOGIN_REFUSED = _REFUSED | {400}  # `/login`: "e-mail/senha inválidos/não cadastrados"
_TRANSIENT = frozenset({408, 429})
_SERVER_ERROR = 500
_LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})
_CHUNK_BYTES = 64 * 1024
_TOKEN = re.compile(r"[\x21-\x7e]+")


class AfdRoute(Enum):
    """As duas rotas que devolvem o AFD 671. Qual serve ao piloto é o item V3."""

    DEVICE = "/report/afd/download671"
    COLLECTOR = "/report/afd_coletor_marcacao/download671"


@dataclass(frozen=True)
class RhidCredentials:
    """O operador do RHiD criado para a integração. `domain` só em ambiente multi-domínio."""

    email: str = field(repr=False)
    password: str = field(repr=False)
    domain: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class RhidAnswer:
    """O corpo de uma resposta 200, fora do `repr` porque traz dado pessoal."""

    body: bytes = field(repr=False)
    charset: str | None


class _Transient(Exception):
    """Falha que uma nova tentativa pode resolver. Interna: nunca sai deste módulo."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args: object, **_kwargs: object) -> None:
        return None


class RhidClient:
    """Fala HTTP com o RHiD e devolve corpo ou erro do port. Não interpreta marcação."""

    def __init__(  # noqa: PLR0913 — limites de rede, todos com default
        self,
        *,
        base_url: str = RHID_BASE_URL,
        timeout_seconds: float = 60.0,
        attempts: int = 3,
        backoff_seconds: float = 1.0,
        max_body_bytes: int = 32 * 1024 * 1024,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        address = urlsplit(base_url)
        local = address.scheme == "http" and address.hostname in _LOOPBACK
        if address.scheme != "https" and not local:
            raise ValueError("o endereço do RHiD precisa ser https")
        if attempts < 1:
            raise ValueError("é preciso ao menos uma tentativa")
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._attempts = attempts
        self._backoff = backoff_seconds
        self._max_body = max_body_bytes
        self._sleep = sleep
        self._opener = urllib.request.build_opener(_NoRedirect)

    def login(self, credentials: RhidCredentials) -> str:
        """Troca a credencial por um token de acesso."""
        payload = {"email": credentials.email, "password": credentials.password}
        if credentials.domain is not None:
            payload["domain"] = credentials.domain
        answer = self._call(
            "o login",
            "/login",
            data=json.dumps(payload).encode(),
            refused=_LOGIN_REFUSED,
        )
        token = self._json_object("o login", answer).get("accessToken")
        if not token:
            # 200 sem token: senha vencida ou cliente bloqueado, pelos campos do `LoginResult`.
            raise TimeRecordSourceCredentialsRefusedError("o RHiD não liberou o acesso no login")
        if not isinstance(token, str) or not _TOKEN.fullmatch(token):
            raise TimeRecordSourceUnexpectedAnswerError("o RHiD devolveu um token inválido")
        return token

    def list_people(self, token: str) -> list[dict[str, Any]]:
        """`GET /person` — sem biometria e sem foto. `/person/withtemplates` nunca é chamada."""
        return self._records("a lista de pessoas", "/person", token)

    def list_devices(self, token: str) -> list[dict[str, Any]]:
        """`GET /device`."""
        return self._records("a lista de relógios", "/device", token)

    def download_afd(self, token: str, route: AfdRoute, query: Mapping[str, int]) -> RhidAnswer:
        """O AFD 671 de um equipamento, ainda em bytes."""
        return self._call("o arquivo de marcações", f"{route.value}?{urlencode(query)}", token)

    def _records(self, what: str, path: str, token: str) -> list[dict[str, Any]]:
        result = self._json_object(what, self._call(what, path, token))
        records = result.get("records")
        if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
            raise TimeRecordSourceUnexpectedAnswerError(f"o RHiD devolveu {what} em outra forma")
        # O Swagger diz que a paginação ainda não vale, e que talvez passe a valer.
        total = result.get("totalRecords")
        if isinstance(total, int) and total > len(records):
            raise TimeRecordSourceUnexpectedAnswerError(f"o RHiD devolveu {what} pela metade")
        return records

    @staticmethod
    def _json_object(what: str, answer: RhidAnswer) -> dict[str, Any]:
        try:
            result = json.loads(answer.body)
        except ValueError:
            result = None
        if not isinstance(result, dict):
            raise TimeRecordSourceUnexpectedAnswerError(f"o RHiD respondeu {what} sem o JSON")
        return result

    def _call(
        self,
        what: str,
        path: str,
        token: str | None = None,
        *,
        data: bytes | None = None,
        refused: frozenset[int] = _REFUSED,
    ) -> RhidAnswer:
        request = urllib.request.Request(self._base_url + path, data=data)
        request.add_header("Accept", "application/json, text/plain")
        if data is not None:
            request.add_header("Content-Type", "application/json")
        if token is not None:
            request.add_header("Authorization", f"Bearer {token}")

        status, answer, failure = 0, None, ""
        for attempt in range(self._attempts):
            if attempt:
                self._sleep(self._backoff * 2 ** (attempt - 1))
            try:
                status, answer = self._attempt(request)
                break
            except _Transient as error:
                failure = str(error)
        else:
            raise TimeRecordSourceUnavailableError(f"o RHiD não entregou {what}: {failure}")

        if status in refused:
            raise TimeRecordSourceCredentialsRefusedError(
                f"o RHiD recusou a credencial para {what} (status {status})"
            )
        if answer is None:
            raise TimeRecordSourceUnexpectedAnswerError(
                f"o RHiD não aceitou o pedido para {what} (status {status})"
            )
        return answer

    def _attempt(self, request: urllib.request.Request) -> tuple[int, RhidAnswer | None]:
        """Uma tentativa: o status e, só no 200, o corpo."""
        deadline = time.monotonic() + self._timeout
        failure = ""
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                if response.status != _OK:
                    return response.status, None
                charset = response.headers.get_content_charset()
                return _OK, RhidAnswer(self._read(response, deadline), charset)
        except urllib.error.HTTPError as error:
            status = error.code
            error.close()
            if status not in _TRANSIENT and status < _SERVER_ERROR:
                return status, None
            failure = f"status {status}"
        except (OSError, http.client.HTTPException) as error:
            failure = type(error).__name__
        # Fora do `except`: assim a exceção original não vai junto nem como contexto.
        raise _Transient(failure)

    def _read(self, response: http.client.HTTPResponse, deadline: float) -> bytes:
        """O corpo inteiro, com teto de tamanho e de tempo total."""
        body = bytearray()
        while chunk := response.read1(_CHUNK_BYTES):
            body += chunk
            if len(body) > self._max_body:
                raise TimeRecordSourceUnexpectedAnswerError("a resposta do RHiD passou do limite")
            if time.monotonic() > deadline:
                raise TimeoutError
        if response.length:  # a conexão caiu antes do `Content-Length`
            raise http.client.IncompleteRead(b"")
        return bytes(body)
