"""Servidor falso do Eyemobile em loopback, para o adapter real (Stage 10.2).

Só faz o que a especificação 1.10.0 afirma (https://docs.eyemobile.com.br/docs.json, SHA-256 no ADR
10.2.0001): as duas chaves em cabeçalho, 401 sem elas, `limit` de 1 a 100 e `offset` obrigatórios,
`{limit, offset, has_more, data}`, e o filtro de `/transactions` por loja e pela hora da venda. A
transação leva os campos da especificação, inclusive o cliente final, para provar que nada dele
passa. O que a especificação não diz está em `assumptions.py`.
"""

import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

ACCESS_KEY = "chave-de-acesso-secreta"
SECRET_KEY = "chave-secreta-de-verdade"
MAX_LIMIT = 100

# O que uma venda traz do cliente final: nada disto pode aparecer do lado de cá.
CUSTOMER_MARKS = ("Fulana de Tal", "12345678909", "+5531999990000", "Rua do Cliente", "<NFe>")


@dataclass
class ScriptedAnswer:
    """Resposta que passa na frente do comportamento normal, uma vez."""

    status: int = 200
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)
    seconds_per_byte: float = 0.0


@dataclass
class EyemobileState:
    """O que o servidor tem e o que já recebeu."""

    shops: list[dict[str, Any]] = field(default_factory=list)
    products: list[dict[str, Any]] = field(default_factory=list)
    sales: list[dict[str, Any]] = field(default_factory=list)
    # Stage 12.5: os pedidos, e os itens de cada um pelo identificador.
    orders: list[dict[str, Any]] = field(default_factory=list)
    order_items: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    scripted: dict[str, list[ScriptedAnswer]] = field(default_factory=dict)
    requests: list[tuple[str, dict[str, str]]] = field(default_factory=list)
    base_url: str = ""

    def paths(self) -> list[str]:
        return [path for path, _ in self.requests]


def shop(shop_id: str, name: str, *, label: str | None = None, status: int = 1) -> dict[str, Any]:
    return {
        "id": shop_id,
        "name": name,
        "label": label,
        "status": status,
        "phone": "+5531000000000",
        "fiscal_document": "00000000000191",
        "csc": "codigo-do-contribuinte",
    }


def product(product_id: object, name: str, *, status: int = 1) -> dict[str, Any]:
    return {"id": product_id, "name": name, "status": status, "sku": None, "gtin": "789"}


def item(product_id: object, name: str, quantity: object, total: object) -> dict[str, Any]:
    return {
        "id": f"i-{product_id}",
        "product_name": name,
        "price": 1,
        "quantity": quantity,
        "subtotal": total,
        "discount": 0,
        "total": total,
        "measure": 1,
        "product": product(product_id, name),
        "transaction_item_complements": [],
    }


def sale(  # noqa: PLR0913 — só opções, todas com default
    sale_id: str,
    at: str,
    *items: dict[str, Any],
    shift: object = None,
    shop_id: str = "loja-1",
    kind: int = 0,
    cancelled: bool = False,
    total: object = None,
) -> dict[str, Any]:
    """Uma transação; sem `shift`, o turno abriu no dia de `at`."""
    return {
        "id": sale_id,
        "time": at,
        "type": kind,
        "cancelled": cancelled,
        "total": sum(float(i["total"]) for i in items) if total is None else total,
        "customer_doc": CUSTOMER_MARKS[1],
        "sat_document": CUSTOMER_MARKS[4],
        "customer": {
            "name": CUSTOMER_MARKS[0],
            "document": CUSTOMER_MARKS[1],
            "phone": CUSTOMER_MARKS[2],
            "address": CUSTOMER_MARKS[3],
        },
        "point": shop(shop_id, "Loja"),
        "shift": {"id": "t", "date": f"{at[:10]}T00:00:00.000Z" if shift is None else shift},
        "transaction_items": list(items),
        "transaction_pays": [{"tef_customer_name": CUSTOMER_MARKS[0], "total": 1}],
        "transaction_delivery": {"address": CUSTOMER_MARKS[3]},
    }


def order(order_id: object, *, shop_id: object = "loja-1", **changes: object) -> dict[str, Any]:
    """Um pedido de entrega própria; `changes` troca qualquer campo da especificação."""
    return {
        "id": order_id,
        "delivery_type": 2,
        "provider": 0,
        "name": "Ana Souza",
        "document": CUSTOMER_MARKS[1],
        "phone": "31 98888-7777",
        "zipcode": "30110-000",
        "address": "Rua das Flores",
        "address2": "apto 3",
        "number": "10",
        "district": "Centro",
        "city": "Belo Horizonte",
        "state": "MG",
        "delivery_comment": "Portão azul",
        "comment": "sem cebola",
        "schedule_starts_at": None,
        "schedule_ends_at": None,
        "receiver_name": None,
        "customer": {
            "name": CUSTOMER_MARKS[0],
            "document": CUSTOMER_MARKS[1],
            "phone": CUSTOMER_MARKS[2],
            "address": CUSTOMER_MARKS[3],
        },
        "point": shop(str(shop_id), "Loja"),
        **changes,
    }


def order_item(at: str | None, total: object, *, status: object = 0) -> dict[str, Any]:
    return {**item("10", "Marmita", 1, total), "registered_time": at, "status": status}


class _Handler(BaseHTTPRequestHandler):
    state: EyemobileState

    def log_message(self, format: str, *args: object) -> None:
        """Silencia o log do `http.server`."""

    def do_GET(self) -> None:
        address = urlsplit(self.path)
        query = {name: values[0] for name, values in parse_qs(address.query).items()}
        path = address.path.removeprefix("/v1")
        self.state.requests.append((path, query))
        queue = self.state.scripted.get(path)
        if queue:
            answer = queue.pop(0)
            self._send(answer.status, answer.body, answer.headers, answer.seconds_per_byte)
            return
        keys = (
            self.headers.get("X-EYEMOBILE-ACCESS-KEY"),
            self.headers.get("X-EYEMOBILE-SECRET-KEY"),
        )
        if keys != (ACCESS_KEY, SECRET_KEY):
            self._error(401, "NOT_AUTHORIZED")
        elif path == "/points":
            self._page(self.state.shops, query)
        elif path == "/products":
            self._page(self.state.products, query)
        elif path == "/transactions":
            self._page(self._filtered(query), query)
        elif path == "/orders":
            self._page(self.state.orders, query)
        elif path.startswith("/orders/") and path.endswith("/items"):
            order_id = path.removeprefix("/orders/").removesuffix("/items")
            self._page(self.state.order_items[order_id], query)
        elif path.startswith("/points/"):
            self._shop(path.removeprefix("/points/"))
        else:
            self._error(404, "NOT_FOUND")

    def _filtered(self, query: dict[str, str]) -> list[dict[str, Any]]:
        start, end = (datetime.fromisoformat(query[name]) for name in ("start", "end"))
        return [
            sale
            for sale in self.state.sales
            if sale["point"]["id"] == query["point_id"]
            and start <= datetime.fromisoformat(sale["time"]) <= end
        ]

    def _shop(self, shop_id: str) -> None:
        for candidate in self.state.shops:
            if candidate["id"] == shop_id:
                self._json(200, candidate)
                return
        self._error(404, "NOT_FOUND")

    def _page(self, records: list[dict[str, Any]], query: dict[str, str]) -> None:
        limit, offset = int(query.get("limit", 0)), int(query.get("offset", -1))
        if not 1 <= limit <= MAX_LIMIT or offset < 0:
            self._error(400, "REQUEST_ERROR")
            return
        end = offset + limit
        self._json(
            200,
            {
                "limit": limit,
                "offset": offset,
                "has_more": len(records) > end,
                "data": records[offset:end],
            },
        )

    def _error(self, status: int, code: str) -> None:
        self._json(status, {"code": code, "message": "recusado"})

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
def eyemobile_server(state: EyemobileState) -> Iterator[EyemobileState]:
    """Sobe o servidor numa porta livre e preenche `state.base_url`."""
    handler = type("Handler", (_Handler,), {"state": state})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    state.base_url = f"http://127.0.0.1:{server.server_port}/v1"
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
