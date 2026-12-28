"""Situação de uma conta na listagem do restaurante (issue #328)."""

from enum import StrEnum


class AccountStatus(StrEnum):
    """`PENDING`: convidada, ainda sem senha definida, mesmo que o convite tenha vencido.

    Conta desativada não existe (issue #259).
    """

    PENDING = "pending"
    ACTIVE = "active"
