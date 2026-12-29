"""Servidor falso do Asaas em loopback, para o adapter real (Stage 13.3).

Só faz o que a documentação pública afirma (https://docs.asaas.com, lida em 2026-12-28): chave no
cabeçalho `access_token`, 401 sem ela, 400 com `errors[].code`, listagem com `data`, cliente e
cobrança com os campos da referência. Aceita cliente duplicado, como o Asaas. O que a documentação
não diz está em `assumptions.py`; os testes o variam mexendo em `payments`.
"""

import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

API_KEY = "$aact_hmlg_chave-secreta-de-teste-0123456789"


@dataclass
class ScriptedAnswer:
    """Resposta que passa na frente do comportamento normal, uma vez."""

    status: int = 200
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)
    delay_seconds: float = 0.0


@dataclass
class AsaasState:
    """O que o servidor tem, o que já recebeu e o que o pagador faz."""

    customers: dict[str, dict[str, Any]] = field(default_factory=dict)
    payments: dict[str, dict[str, Any]] = field(default_factory=dict)
    requests: list[tuple[str, str, dict[str, str], dict[str, Any]]] = field(default_factory=list)
    headers: list[dict[str, str]] = field(default_factory=list)
    scripted: list[ScriptedAnswer] = field(default_factory=list)
    base_url: str = ""

    def calls(self) -> list[str]:
        return [f"{method} {path}" for method, path, _, _ in self.requests]

    def pay(self, provider_reference: str, paid_on: date | None = None) -> None:
        """O cartão foi aprovado: confirmado, e o dinheiro só entra em um mês."""
        self.payments[provider_reference].update(
            status="CONFIRMED",
            confirmedDate=paid_on.isoformat() if paid_on else None,
            creditCard={"creditCardNumber": "8829", "creditCardToken": "tok-do-cartao"},
        )

    def expire(self, provider_reference: str) -> None:
        self.payments[provider_reference]["status"] = "OVERDUE"

    def refund(self, provider_reference: str) -> None:
        self.payments[provider_reference]["status"] = "REFUNDED"

    def notice(self, provider_reference: str, event: str = "PAYMENT_CONFIRMED") -> dict[str, Any]:
        """O corpo do aviso, com a cobrança inteira como o Asaas a manda."""
        payment = self.payments.get(provider_reference, {"id": provider_reference})
        return {"id": f"evt_{provider_reference}&{event}", "event": event, "payment": payment}


class _Handler(BaseHTTPRequestHandler):
    state: AsaasState

    def log_message(self, format: str, *args: object) -> None:
        """Silencia o log do `http.server`."""

    def _handle(self) -> None:
        address = urlsplit(self.path)
        query = {name: values[0] for name, values in parse_qs(address.query).items()}
        length = int(self.headers.get("Content-Length") or 0)
        payload = json.loads(self.rfile.read(length)) if length else {}
        self.state.requests.append((self.command, address.path, query, payload))
        self.state.headers.append({name.lower(): value for name, value in self.headers.items()})
        if self.state.scripted:
            answer = self.state.scripted.pop(0)
            time.sleep(answer.delay_seconds)
            self._send(answer.status, answer.body, answer.headers)
        elif self.headers.get("access_token") != API_KEY:
            self._error(401, "invalid_access_token")
        else:
            self._route(address.path.strip("/").split("/"), query, payload)

    do_GET = do_POST = do_PUT = do_DELETE = _handle

    def _route(self, parts: list[str], query: dict[str, str], payload: dict[str, Any]) -> None:
        store = {"customers": self.state.customers, "payments": self.state.payments}[parts[0]]
        if len(parts) == 1:
            if self.command == "GET":
                wanted = query["externalReference"]
                data = [i for i in store.values() if i.get("externalReference") == wanted]
                self._json({"object": "list", "hasMore": False, "data": data})
            else:
                self._create(parts[0], store, payload)
        elif parts[1] not in store:
            self._send(404, b"", {})
        elif self.command == "GET":
            self._json(store[parts[1]])
        elif self.command == "PUT":
            store[parts[1]].update(payload)
            self._json(store[parts[1]])
        elif store[parts[1]].get("status") in ("PENDING", "OVERDUE"):
            store[parts[1]]["deleted"] = True
            self._json({"deleted": True, "id": parts[1]})
        else:
            self._error(400, "invalid_action")

    def _create(self, kind: str, store: dict[str, dict[str, Any]], payload: dict[str, Any]) -> None:
        number = len(store) + 1
        if kind == "customers":
            created = {"id": f"cus_{number:012}", "deleted": False, **payload}
        elif payload["customer"] not in self.state.customers:
            self._error(400, "invalid_customer")
            return
        else:
            created = {
                "id": f"pay_{number:012}",
                "status": "PENDING",
                "deleted": False,
                "invoiceUrl": f"https://www.asaas.com/i/{number:012}",
                **payload,
            }
        store[created["id"]] = created
        self._json(created)

    def _error(self, status: int, code: str) -> None:
        body = {"errors": [{"code": code, "description": "texto com 24971563792"}]}
        self._send(status, json.dumps(body).encode(), {"Content-Type": "application/json"})

    def _json(self, value: object) -> None:
        self._send(200, json.dumps(value).encode(), {"Content-Type": "application/json"})

    def _send(self, status: int, body: bytes, headers: dict[str, str]) -> None:
        try:
            self.send_response(status)
            for name, value in {"Content-Length": str(len(body)), **headers}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)
        except OSError:  # o cliente desistiu no meio
            return


@contextmanager
def asaas_server(state: AsaasState) -> Iterator[AsaasState]:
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
