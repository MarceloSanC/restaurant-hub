"""O servidor falso do Eyemobile com eventos e criação de pedido (Stage 11.5).

Soma ao de `eyemobile_server.py` as rotas `/events`, `/events/{id}/points/{id}` e `POST /orders` da
especificação 1.10.0. A resposta do pedido traz o cliente, para provar que nada dele passa.
"""

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import ThreadingHTTPServer
from typing import Any

from tests.fakes.features.pos import eyemobile_server as eye

RELEASED = 4


@dataclass
class OrderState(eye.EyemobileState):
    """Attributes:
    events: os eventos, cada um com as lojas dele em `event_shops`.
    orders: os corpos de `POST /orders` aceitos.
    order_answers: respostas na frente da normal; `None` derruba a conexão **depois** de aceitar.
    posts: quantas vezes `POST /orders` foi chamado.
    """

    events: list[dict[str, Any]] = field(default_factory=list)
    event_shops: dict[str, set[str]] = field(default_factory=dict)
    orders: list[dict[str, Any]] = field(default_factory=list)
    order_answers: list[eye.ScriptedAnswer | None] = field(default_factory=list)
    posts: int = 0


def event(
    event_id: str,
    *,
    start: str = "2026-01-01T00:00:00.000Z",
    end: str | None = "2036-01-01T00:00:00.000Z",
    status: int = RELEASED,
) -> dict[str, Any]:
    return {"id": event_id, "name": "Salão", "start": start, "end": end, "status": status}


def open_state(shop_id: str = "loja-1") -> OrderState:
    """Uma loja num evento aberto."""
    return OrderState(events=[event("ev-1")], event_shops={"ev-1": {shop_id}})


class _Handler(eye._Handler):
    state: OrderState

    def do_GET(self) -> None:
        path = self.path.split("?")[0].removeprefix("/v1")
        if path != "/events" and not path.startswith("/events/"):
            super().do_GET()
            return
        self.state.requests.append((path, {}))
        queue = self.state.scripted.get(path)
        if queue:
            answer = queue.pop(0)
            self._send(answer.status, answer.body, answer.headers)
        elif not self._has_keys():
            self._error(401, "NOT_AUTHORIZED")
        elif path == "/events":
            page = {"limit": 100, "offset": 0, "has_more": False, "data": self.state.events}
            self._json(200, page)
        else:
            _, _, event_id, _, shop_id = path.split("/")
            if shop_id in self.state.event_shops.get(event_id, set()):
                self._json(200, {"point": eye.shop(shop_id, "Loja")})
            else:
                self._error(404, "NOT_FOUND")

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path != "/v1/orders":
            self._error(404, "NOT_FOUND")
            return
        self.state.posts += 1
        answer = self.state.order_answers.pop(0) if self.state.order_answers else _NORMAL
        if answer is not _NORMAL and answer is not None:
            self._send(answer.status, answer.body, answer.headers, answer.seconds_per_byte)
            return
        if not self._has_keys():
            self._error(401, "NOT_AUTHORIZED")
            return
        order = json.loads(body)
        self.state.orders.append(order)
        if answer is None:
            self.close_connection = True
            return
        name, document, phone, address, _ = eye.CUSTOMER_MARKS
        customer = {"name": name, "document": document, "phone": phone, "address": address}
        order_id = f"pedido-{len(self.state.orders)}"
        self._json(200, {"order": {**order, "id": order_id, "customer": customer}})

    def _has_keys(self) -> bool:
        return (
            self.headers.get("X-EYEMOBILE-ACCESS-KEY"),
            self.headers.get("X-EYEMOBILE-SECRET-KEY"),
        ) == (eye.ACCESS_KEY, eye.SECRET_KEY)


_NORMAL = eye.ScriptedAnswer()


@contextmanager
def order_server(state: OrderState) -> Iterator[OrderState]:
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
