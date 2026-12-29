"""Quantos cadastros uma origem e um e-mail podem pedir, e em quanto tempo (ADR 13.5.0002)."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Final

from restaurant_hub.features.billing.domain.exceptions.errors import InvalidSignupError

# A mensagem de recusa diz "espere uma hora": as duas mudam juntas.
SIGNUP_WINDOW: Final = timedelta(hours=1)


@dataclass(frozen=True)
class SignupLimits:
    """Os tetos dentro da janela; os números vêm da configuração.

    Attributes:
        per_origin: pedidos de um mesmo endereço de rede.
        per_email: pedidos para um mesmo e-mail, com conta ou sem.
        window: o tempo em que um pedido conta.
    """

    per_origin: int
    per_email: int
    window: timedelta

    def __post_init__(self) -> None:
        if self.per_origin < 1 or self.per_email < 1:
            raise InvalidSignupError("o limite de tentativas é de ao menos uma")
        if self.window <= timedelta(0):
            raise InvalidSignupError("a janela do limite de tentativas precisa ser positiva")
