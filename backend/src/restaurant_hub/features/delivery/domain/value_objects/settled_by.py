"""Por onde o desfecho de uma parada foi marcado (ADR 12.4.0001)."""

from enum import StrEnum


class SettledBy(StrEnum):
    """Pela equipe, com conta, ou pelo link do entregador, que não é conta de ninguém."""

    TEAM = "team"
    COURIER_LINK = "courier_link"
