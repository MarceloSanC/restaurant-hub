"""`OrderIntake` sobre a API pública do Eyemobile (Stage 11.5, ADR 11.5.0001).

Duas partes, com regras opostas:

1. **achar o evento da loja** só lê, pelo `EyemobileClient`, que repete o que é passageiro;
2. **`POST /orders`** vai uma vez só, sobre `http.client`: abrir a conexão é um passo à parte, e é
   ele que separa "nada saiu daqui" de "não se sabe" (L-OI2). A rota não documenta chave de
   idempotência, e a RFC 9110 §9.2.2 não deixa repetir às cegas.

A resposta traz dados de cliente; daqui só sai o `id` do pedido.
"""

import http.client
import json
import logging
import time
from typing import Any, Final
from urllib.parse import quote, urlsplit

from restaurant_hub.features.pos.adapters.out.eyemobile import order_assumptions as assumptions
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_client import (
    EyemobileClient,
    EyemobileOperation,
)
from restaurant_hub.features.pos.application.errors import (
    SalesFeedBusyError,
    SalesFeedCredentialsRefusedError,
    SalesFeedError,
)
from restaurant_hub.features.pos.application.ports.out.order_intake import (
    IntakeAnswer,
    IntakeOutcome,
    IntakeProblem,
    PosOrder,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from restaurant_hub.shared.application.ports.out.clock import Clock

logger = logging.getLogger(__name__)

_OK: Final = 200
_UNIT_MEASURE: Final = 1  # especificação: 1 - UNIDADE
_MAX_ANSWER_BYTES: Final = 1024 * 1024
_CHUNK_BYTES: Final = 64 * 1024


class EyemobileOrderIntake:
    """Implementa `OrderIntake`."""

    def __init__(self, client: EyemobileClient, clock: Clock) -> None:
        self._client = client
        self._clock = clock

    def send(self, credentials: PosCredentials, shop_id: str, order: PosOrder) -> IntakeAnswer:
        try:
            event_id = self._open_event(self._client.start(credentials), shop_id)
        except SalesFeedError as error:
            return _not_sent(_reading_problem(error))
        if event_id is None:
            return _not_sent(IntakeProblem.NO_OPEN_EVENT)
        return self._post(credentials, _payload(event_id, shop_id, order))

    def _open_event(self, operation: EyemobileOperation, shop_id: str) -> str | None:
        """O único evento aberto agora que tem a loja; com nenhum ou dois, não se adivinha."""
        now = self._clock.now()
        found = [
            event_id
            for event in operation.records("a lista de eventos", "/events")
            if isinstance(event_id := event.get("id"), str)
            and event_id
            and assumptions.event_is_open(event, now)
            and operation.exists(
                "a loja do evento",
                f"/events/{quote(event_id, safe='')}/points",
                shop_id,
                assumptions.SHOP_NOT_IN_EVENT,
            )
        ]
        return found[0] if len(found) == 1 else None

    def _post(self, credentials: PosCredentials, payload: dict[str, Any]) -> IntakeAnswer:
        address = urlsplit(self._client.base_url)
        kind = http.client.HTTPSConnection if address.scheme == "https" else _PLAIN
        connection = kind(address.hostname or "", address.port, timeout=self._client.timeout)
        try:
            try:
                connection.connect()
            except OSError as error:
                logger.warning("Eyemobile: sem conexão para o pedido (%s)", type(error).__name__)
                return _not_sent(IntakeProblem.UNAVAILABLE)
            try:
                # Daqui em diante o pedido pode ter entrado, mesmo que a resposta não chegue.
                connection.request(
                    "POST",
                    f"{address.path}/orders",
                    body=json.dumps(payload).encode(),
                    headers={
                        "Accept": "application/json",
                        "Content-Type": "application/json",
                        "X-EYEMOBILE-ACCESS-KEY": credentials.access_key,
                        "X-EYEMOBILE-SECRET-KEY": credentials.secret_key,
                    },
                )
                response = connection.getresponse()
                return _interpret(response.status, self._read(response))
            except (OSError, http.client.HTTPException) as error:
                logger.warning("Eyemobile: resposta do pedido perdida (%s)", type(error).__name__)
                return _unknown()
        finally:
            connection.close()

    def _read(self, response: http.client.HTTPResponse) -> bytes:
        """O corpo, com teto de tamanho e de tempo total."""
        deadline = time.monotonic() + self._client.timeout
        body = bytearray()
        while chunk := response.read1(_CHUNK_BYTES):
            body += chunk
            if len(body) > _MAX_ANSWER_BYTES or time.monotonic() > deadline:
                raise TimeoutError
        return bytes(body)


_PLAIN: Final = http.client.HTTPConnection  # só loopback: o cliente recusa outro endereço sem TLS


def _payload(event_id: str, shop_id: str, order: PosOrder) -> dict[str, Any]:
    return {
        "event_id": event_id,
        "point_id": shop_id,
        "delivery_type": assumptions.TABLE_DELIVERY_TYPE,
        "reference_key": order.reference,
        "comment": order.label,
        "order_items": [
            {
                **assumptions.product_reference(line.product_code),
                # O JSON deles é número; com duas casas, o `float` escreve os mesmos dígitos.
                "price": float(line.unit_price),
                "quantity": line.quantity,
                "measure": _UNIT_MEASURE,
            }
            for line in order.lines
        ],
    }


def _interpret(status: int, body: bytes) -> IntakeAnswer:
    """O que o status e o corpo dizem do pedido (P4)."""
    if status == _OK:
        order_id = _order_id(body)
        if order_id is not None:
            return IntakeAnswer(IntakeOutcome.ACCEPTED, pos_order_id=order_id)
    logger.warning("Eyemobile: pedido não confirmado (status %d)", status)
    if status in assumptions.KEYS_REFUSED:
        return _not_sent(IntakeProblem.KEYS_REFUSED)
    if status == assumptions.TOO_MANY:
        return _not_sent(IntakeProblem.BUSY)
    if status in assumptions.NOT_ACCEPTED:
        return IntakeAnswer(IntakeOutcome.REFUSED, problem=IntakeProblem.REFUSED)
    return _unknown()


def _order_id(body: bytes) -> str | None:
    """`order.id` da resposta, ou `None` se ela não é a da especificação."""
    try:
        answer = json.loads(body)
    except (ValueError, RecursionError):
        return None
    order = answer.get("order") if isinstance(answer, dict) else None
    order_id = order.get("id") if isinstance(order, dict) else None
    if isinstance(order_id, int) and not isinstance(order_id, bool):
        return str(order_id)
    if isinstance(order_id, str) and order_id.strip() and order_id.isprintable():
        return order_id.strip()
    return None


def _reading_problem(error: SalesFeedError) -> IntakeProblem:
    if isinstance(error, SalesFeedCredentialsRefusedError):
        return IntakeProblem.KEYS_REFUSED
    if isinstance(error, SalesFeedBusyError):
        return IntakeProblem.BUSY
    return IntakeProblem.UNAVAILABLE


def _not_sent(problem: IntakeProblem) -> IntakeAnswer:
    return IntakeAnswer(IntakeOutcome.NOT_SENT, problem=problem)


def _unknown() -> IntakeAnswer:
    return IntakeAnswer(IntakeOutcome.UNKNOWN, problem=IntakeProblem.ANSWER_LOST)
