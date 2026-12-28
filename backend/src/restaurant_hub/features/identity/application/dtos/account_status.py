"""Situação de uma conta na listagem do restaurante (issue #328)."""

from enum import StrEnum


class AccountStatus(StrEnum):
    """`PENDING`: convidada, ainda sem senha definida, mesmo que o convite tenha vencido.

    `DISABLED`: desativada (issue #259, ADR 0.0.0036). Vence `PENDING`: uma conta convidada
    e desativada não entra nem aceitando o convite.
    """

    PENDING = "pending"
    ACTIVE = "active"
    DISABLED = "disabled"
