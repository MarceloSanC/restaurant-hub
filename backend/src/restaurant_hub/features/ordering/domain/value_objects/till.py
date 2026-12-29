"""Os três conjuntos do envio ao caixa: onde o pedido está, o que falta fazer e por quê.

`till` é o caixa, isto é, o PDV do restaurante visto pela equipe do salão (Stage 11.5).
"""

from enum import StrEnum


class TillState(StrEnum):
    """Onde o envio do pedido está."""

    PENDING = "pending"  # espera a próxima tentativa
    SENDING = "sending"  # uma tentativa está em curso
    SENT = "sent"  # o PDV confirmou
    UNCERTAIN = "uncertain"  # saiu daqui, e não se sabe se entrou lá
    FAILED = "failed"  # não entrou, e não se tenta mais
    BY_HAND = "by_hand"  # alguém cuidou dele no caixa
    WITHDRAWN = "withdrawn"  # cancelado antes de sair


class TillTask(StrEnum):
    """O que uma pessoa tem de fazer no caixa."""

    TYPE_ORDER = "type_order"  # digitar o pedido inteiro
    TYPE_ITEMS = "type_items"  # digitar só os itens que ficaram de fora
    CHECK_ORDER = "check_order"  # ver se está lá; se não estiver, digitar ou reenviar
    REMOVE_ORDER = "remove_order"  # cancelar lá o pedido cancelado aqui


class TillProblem(StrEnum):
    """Por que o pedido, ou parte dele, não está no caixa."""

    # Do PDV; os mesmos valores da fachada de `pos`.
    UNAVAILABLE = "unavailable"
    BUSY = "busy"
    KEYS_REFUSED = "keys_refused"
    NOT_CONNECTED = "not_connected"
    NO_OPEN_EVENT = "no_open_event"
    REFUSED = "refused"
    ANSWER_LOST = "answer_lost"
    # Daqui.
    NO_POS_CODE = "no_pos_code"
    LATE = "late"
    HELD = "held"  # alguém o tirou da fila para digitar
