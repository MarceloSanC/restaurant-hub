"""Erros da camada de aplicação do BC timeclock.

Duas raízes, uma por significado (ADR 3.9.0001): regra de negócio que só o conjunto gravado
revela descende de `TimeclockError`; recurso inexistente, pedido malformado e falha da fonte,
de `TimeclockApplicationError`. Nenhuma mensagem cita a referência de uma pessoa, um horário
batido, uma credencial ou o conteúdo recebido da fonte: mensagem de erro acaba em log.
"""

from restaurant_hub.features.timeclock.domain.exceptions.errors import TimeclockError
from restaurant_hub.shared.application.errors import ApplicationError


class TimeclockApplicationError(ApplicationError):
    """Raiz das falhas de caso de uso de ponto que não são regra de negócio."""


# --- a fonte de marcações -------------------------------------------------------------------


class TimeRecordSourceError(TimeclockApplicationError):
    """A fonte de marcações não pôde ser lida.

    A mensagem nunca traz credencial, documento nem conteúdo recebido.
    """


class TimeRecordSourceUnavailableError(TimeRecordSourceError):
    """A fonte não respondeu a tempo ou falhou do lado dela. Tentar mais tarde pode bastar."""


class TimeRecordSourceCredentialsRefusedError(TimeRecordSourceError):
    """A credencial não foi aceita, ou não alcança o que se pediu. Alguém precisa corrigi-la."""


class TimeRecordSourceUnexpectedAnswerError(TimeRecordSourceError):
    """A fonte respondeu, mas não com o que o contrato dela promete."""


class TimeRecordSourceNotConfiguredError(TimeRecordSourceError):
    """O restaurante, ou a unidade, não tem esta fonte configurada (L-TR5)."""


# --- o pedido -------------------------------------------------------------------------------


class InvalidAttendanceRequestError(TimeclockApplicationError):
    """Pedido malformado: período invertido ou longo demais."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"pedido de ponto inválido: {reason}")


class UnitTimezoneUnavailableError(TimeclockApplicationError):
    """Sem o fuso da unidade não há como comparar a escala com as marcações."""

    def __init__(self, unit_id: str) -> None:
        super().__init__(f"fuso horário indisponível para a unidade {unit_id!r}")


class ClockPersonNotFoundError(TimeclockApplicationError):
    """A referência não aparece nas marcações da unidade nem, se foi pedido, no relógio."""

    def __init__(self) -> None:
        super().__init__("pessoa do relógio não encontrada na unidade")


class LinkedEmployeeNotFoundError(TimeclockApplicationError):
    """O registro não existe ativo na unidade; o de outra unidade é indistinguível."""

    def __init__(self, employee_id: str) -> None:
        super().__init__(f"funcionário não encontrado na unidade: {employee_id!r}")


class ClockPersonLinkNotFoundError(TimeclockApplicationError):
    """O registro não está ligado a nenhuma pessoa do relógio na unidade."""

    def __init__(self) -> None:
        super().__init__("vínculo com a pessoa do relógio não encontrado na unidade")


# --- regra que só o conjunto gravado revela ---------------------------------------------------


class ClockSourceUnitMismatchError(TimeclockError):
    """A fonte já guardou marcações de outra unidade: na v1, uma fonte atende uma só."""

    def __init__(self, source_id: str) -> None:
        super().__init__(f"a fonte {source_id!r} já pertence a outra unidade")


class ClockPersonAlreadyLinkedError(TimeclockError):
    """A pessoa do relógio já está ligada a outro registro da unidade."""

    def __init__(self) -> None:
        super().__init__("esta pessoa do relógio já está vinculada a outro funcionário")


class EmployeeAlreadyLinkedError(TimeclockError):
    """O registro já está ligado a outra pessoa do relógio."""

    def __init__(self, employee_id: str) -> None:
        super().__init__(f"funcionário já vinculado a outra pessoa do relógio: {employee_id!r}")
