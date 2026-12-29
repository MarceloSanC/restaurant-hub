"""Erros da camada de aplicação do BC delivery (ADR 3.9.0001).

Sob `DeliveryApplicationError`, o caso de uso que não pôde ser atendido; a regra de negócio é do
domínio. Nenhuma mensagem leva dado do cliente (ADR 12.1.0002).
"""

from restaurant_hub.shared.application.errors import ApplicationError


class DeliveryApplicationError(ApplicationError):
    """Raiz das falhas de caso de uso de delivery que não são regra de negócio."""


class CourierNotFoundError(DeliveryApplicationError):
    """Entregador inexistente **na unidade consultada**; o de outra é indistinguível."""

    def __init__(self, courier_id: str) -> None:
        super().__init__(f"entregador não encontrado: {courier_id!r}")


class DeliveryNotFoundError(DeliveryApplicationError):
    """Entrega inexistente **na unidade consultada**; a de outra é indistinguível."""

    def __init__(self, delivery_id: str) -> None:
        super().__init__(f"entrega não encontrada: {delivery_id!r}")


class CourierVersionConflictError(DeliveryApplicationError):
    """A versão do entregador que o editor viu não é a gravada (ADR 12.1.0001)."""

    def __init__(self, expected_version: int, current_version: int) -> None:
        super().__init__(
            f"o entregador mudou: versão esperada {expected_version}, atual {current_version}"
        )


class DeliveryVersionConflictError(DeliveryApplicationError):
    """A versão da entrega sobre a qual se decidiu não é a gravada (ADR 12.1.0001)."""

    def __init__(self, expected_version: int, current_version: int) -> None:
        super().__init__(
            f"a entrega mudou: versão esperada {expected_version}, atual {current_version}"
        )


class InvalidDeliveryDayError(DeliveryApplicationError):
    """Dia pedido na ponta do calendário, sem começo ou fim representável."""

    def __init__(self) -> None:
        super().__init__("dia fora do calendário")


class UnitTimezoneUnavailableError(DeliveryApplicationError):
    """A unidade não tem um fuso utilizável, e sem ele não há "dia"."""

    def __init__(self, unit_id: str) -> None:
        super().__init__(f"fuso da unidade indisponível: {unit_id!r}")


class RunNotFoundError(DeliveryApplicationError):
    """Saída inexistente **na unidade consultada**; a de outra é indistinguível."""

    def __init__(self, run_id: str) -> None:
        super().__init__(f"saída não encontrada: {run_id!r}")


class RunVersionConflictError(DeliveryApplicationError):
    """A versão da saída sobre a qual se decidiu não é a gravada (ADR 12.3.0001)."""

    def __init__(self, expected_version: int, current_version: int) -> None:
        super().__init__(
            f"a saída mudou: versão esperada {expected_version}, atual {current_version}"
        )


class DeliveryInOpenRunError(DeliveryApplicationError):
    """Alguma das entregas já está em outra saída aberta (L-RU3)."""

    def __init__(self) -> None:
        super().__init__("uma das entregas já está em outra saída aberta")


class CourierLinkNotAvailableError(DeliveryApplicationError):
    """O link não abre saída nenhuma: inventado, trocado, revogado, de outro entregador ou de saída
    encerrada ou cancelada. A mensagem é a mesma em todos os casos (ADR 12.4.0001).
    """

    def __init__(self) -> None:
        super().__init__("link indisponível; peça o link atual ao restaurante")


class TooManyRequestsError(DeliveryApplicationError):
    """O link ou a origem passou do limite do minuto."""

    def __init__(self, retry_after: int) -> None:
        super().__init__("muitas requisições; espere um pouco e tente de novo")
        self.retry_after = retry_after


# A chave do envio, ao criar.


class CourierRequestReusedError(DeliveryApplicationError):
    """A chave do envio já serviu a outro cadastro nesta unidade (ADR 12.1.0001)."""

    def __init__(self) -> None:
        super().__init__("este envio já foi usado para outro cadastro; atualize a lista")


class DeliveryRequestReusedError(DeliveryApplicationError):
    """A chave do envio já serviu a outra entrega nesta unidade (ADR 12.1.0001)."""

    def __init__(self) -> None:
        super().__init__("este envio já foi usado para outra entrega; atualize a lista")


# Stage 12.5 — a importação dos pedidos do PDV.


class InvalidImportDayError(DeliveryApplicationError):
    """Só se trazem os pedidos de hoje ou de ontem, no relógio da unidade."""

    def __init__(self) -> None:
        super().__init__("só dá para trazer os pedidos de hoje ou de ontem")


class PosKeysNeededError(DeliveryApplicationError):
    """Faltam as chaves do PDV, ou precisam ser gravadas de novo; a mensagem diz qual dos dois."""


class PosShopNeededError(DeliveryApplicationError):
    """Falta ligar a unidade a uma loja do PDV, ou a ligada não existe mais."""


class PosUnavailableError(DeliveryApplicationError):
    """Não deu para consultar o PDV agora; repetir depois pode resolver."""


class PosUnexpectedAnswerError(DeliveryApplicationError):
    """O PDV respondeu algo que não se entende."""
