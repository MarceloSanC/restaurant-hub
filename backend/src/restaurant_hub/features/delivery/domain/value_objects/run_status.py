"""Os estados da saída (ADR 12.3.0001)."""

from enum import StrEnum


class RunStatus(StrEnum):
    """Em montagem → em rota → encerrada; a que não sai é cancelada."""

    PLANNED = "planned"
    EN_ROUTE = "en_route"
    FINISHED = "finished"
    CANCELLED = "cancelled"

    @property
    def is_open(self) -> bool:
        """`True` enquanto a saída segura as entregas dela, em montagem ou em rota."""
        return self in (RunStatus.PLANNED, RunStatus.EN_ROUTE)
