"""Exceções de domínio do BC timeclock.

Uma raiz (`TimeclockError`), como nos outros BCs (ADR 3.9.0001). Os motivos não citam horário
nem referência de pessoa: marcação é dado pessoal, e mensagem de erro acaba em log.
"""

from restaurant_hub.shared.domain.exceptions.base import DomainError


class TimeclockError(DomainError):
    """Erro de negócio do bounded context timeclock."""


class InvalidIdentifierError(TimeclockError):
    """Identificador vazio ou só com espaços."""

    def __init__(self, entity: str) -> None:
        super().__init__(f"identificador de {entity} não pode ser vazio")


class InvalidTimeRecordError(TimeclockError):
    """Marcação malformada: NSR não positivo, ou instante sem fuso ou com segundos."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"marcação inválida: {reason}")


class InvalidPlannedShiftError(TimeclockError):
    """Turno previsto malformado: horários ou minutos fora do que a escala produz."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"turno previsto inválido: {reason}")


class InvalidToleranceConfigError(TimeclockError):
    """Tolerância fora da faixa aceita, ou que não é minuto inteiro."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"tolerância inválida: {reason}")


class InvalidDayCutoffError(TimeclockError):
    """Horário de corte com fuso ou que não é de minuto inteiro."""

    def __init__(self) -> None:
        super().__init__("horário de corte deve ser ingênuo e de minuto inteiro")


class InvalidReconciliationInputError(TimeclockError):
    """Insumo da conciliação incoerente: dias invertidos, turno de outra pessoa ou repetido."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"insumo da conciliação inválido: {reason}")
