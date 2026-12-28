"""Servidor falso do RHiD em loopback, para o adapter real (Stage 7.3).

Só faz o que o Swagger do RHiD afirma (versão 0.0.1,
https://www.rhid.com.br/v2/swagger.svc/swagger.json, SHA-256 no ADR 7.1.0001):

- `POST /login`: 200 com `accessToken`, ou 400 com `{"code": 400, "error": ...}`;
- demais rotas: `Authorization: Bearer {token}`; token inválido é **400**, e 401 é tipo de
  acesso sem permissão;
- AFD 671: a partir de `nsrInicial`, até `limit` registros; `limit` acima de 50000 é 400;
- `/person` e `/device`: `{"totalRecords", "records"}`, com os campos dos exemplos.

O que o Swagger não diz (a forma do corpo, o que vem sem datas, se `nsrInicial` inclui o
próprio número) está em `assumptions.py`, e aqui é parâmetro: os testes rodam as variantes.
"""

import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

from tests.fakes.features.timeclock import afd_builder

EMAIL = "integracao@exemplo.com"
PASSWORD = "senha-secreta-do-operador"
TOKEN = "token.secreto.assinado"
EQUIPMENT_ID = 55
MAX_LIMIT = 50_000


@dataclass
class ScriptedAnswer:
    """Resposta que passa na frente do comportamento normal, uma vez."""

    status: int = 200
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)
    seconds_per_byte: float = 0.0


@dataclass
class RhidState:
    """O que o servidor tem e o que já recebeu."""

    lines: list[str] = field(default_factory=list)
    people: list[dict[str, Any]] = field(default_factory=list)
    devices: list[dict[str, Any]] = field(default_factory=list)
    scripted: dict[str, list[ScriptedAnswer]] = field(default_factory=dict)
    requests: list[tuple[str, dict[str, str]]] = field(default_factory=list)
    logins: list[dict[str, str]] = field(default_factory=list)
    afd_as_json: bool = False
    first_nsr_is_exclusive: bool = False
    base_url: str = ""

    def paths(self) -> list[str]:
        return [path for path, _ in self.requests]


class _Handler(BaseHTTPRequestHandler):
    state: RhidState

    def log_message(self, format: str, *args: object) -> None:
        """Silencia o log do `http.server`."""

    def do_POST(self) -> None:
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.state.logins.append(payload)
        path = self._enter()
        if self._scripted(path):
            return
        if path == "/login" and (payload["email"], payload["password"]) == (EMAIL, PASSWORD):
            self._json(200, {"accessToken": TOKEN, "expiredPassword": False, "isPerson": False})
        else:
            self._json(400, {"code": 400, "error": "Invalid credentials."})

    def do_GET(self) -> None:
        path = self._enter()
        if self._scripted(path):
            return
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            self._json(400, "Invalid token")
        elif path == "/person":
            self._records(self.state.people)
        elif path == "/device":
            self._records(self.state.devices)
        elif path in ("/report/afd/download671", "/report/afd_coletor_marcacao/download671"):
            self._afd(self.state.requests[-1][1])
        else:
            self._send(404, b"", {})

    def _enter(self) -> str:
        address = urlsplit(self.path)
        query = {name: values[0] for name, values in parse_qs(address.query).items()}
        self.state.requests.append((address.path, query))
        return address.path

    def _scripted(self, path: str) -> bool:
        queue = self.state.scripted.get(path)
        if not queue:
            return False
        answer = queue.pop(0)
        self._send(answer.status, answer.body, answer.headers, answer.seconds_per_byte)
        return True

    def _afd(self, query: dict[str, str]) -> None:
        limit = int(query.get("limit", MAX_LIMIT))
        if limit > MAX_LIMIT:
            self._json(400, "Limit bigger than 50000")
            return
        first = int(query.get("nsrInicial", 0)) + self.state.first_nsr_is_exclusive
        page = [line for line in self.state.lines if int(line[:9]) >= first][:limit]
        text = afd_builder.afd(*page)
        if self.state.afd_as_json:
            self._json(200, text)
        else:
            self._send(200, text.encode("iso-8859-1"), {"Content-Type": "text/plain"})

    def _records(self, records: list[dict[str, Any]]) -> None:
        self._json(200, {"totalRecords": len(records), "records": records})

    def _json(self, status: int, value: object) -> None:
        self._send(status, json.dumps(value).encode(), {"Content-Type": "application/json"})

    def _send(
        self, status: int, body: bytes, headers: dict[str, str], seconds_per_byte: float = 0.0
    ) -> None:
        self.send_response(status)
        for name, value in {"Content-Length": str(len(body)), **headers}.items():
            self.send_header(name, value)
        self.end_headers()
        if not seconds_per_byte:
            self.wfile.write(body)
            return
        with suppress(OSError):  # o cliente desiste no meio
            for byte in body:
                self.wfile.write(bytes([byte]))
                time.sleep(seconds_per_byte)


@contextmanager
def rhid_server(state: RhidState) -> Iterator[RhidState]:
    """Sobe o servidor numa porta livre e preenche `state.base_url`."""
    handler = type("Handler", (_Handler,), {"state": state})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    state.base_url = f"http://127.0.0.1:{server.server_port}"
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
