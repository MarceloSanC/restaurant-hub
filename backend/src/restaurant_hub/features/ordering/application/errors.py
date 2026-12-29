"""Erros da camada de aplicação do BC ordering.

Duas raízes, uma por significado (ADR 3.9.0001): sob `OrderingError`, a regra que só o conjunto
gravado revela (nome repetido, mesa já aberta); sob `OrderingApplicationError`, o caso de uso que
não pôde ser atendido (recurso inexistente na unidade, versão que mudou, limite do minuto).
"""

from restaurant_hub.features.ordering.domain.exceptions.errors import OrderingError
from restaurant_hub.shared.application.errors import ApplicationError


class OrderingApplicationError(ApplicationError):
    """Raiz das falhas de caso de uso de ordering que não são regra de negócio."""


class DiningTableNotFoundError(OrderingApplicationError):
    """Mesa inexistente na unidade; a de outra unidade ou restaurante é indistinguível."""

    def __init__(self, table_id: str) -> None:
        super().__init__(f"mesa não encontrada: {table_id!r}")


class TableServiceNotFoundError(OrderingApplicationError):
    """Atendimento inexistente na unidade; o alheio é indistinguível."""

    def __init__(self, service_id: str) -> None:
        super().__init__(f"atendimento não encontrado: {service_id!r}")


class OrderNotFoundError(OrderingApplicationError):
    """Pedido inexistente na unidade; o alheio é indistinguível."""

    def __init__(self, order_id: str) -> None:
        super().__init__(f"pedido não encontrado: {order_id!r}")


class OrderVersionConflictError(OrderingApplicationError):
    """Alguém mudou o pedido depois que esta pessoa o viu; ela relê e decide de novo."""

    def __init__(self, expected_version: int, current_version: int) -> None:
        super().__init__(
            f"o pedido mudou: versão esperada {expected_version}, versão atual {current_version}"
        )
        self.expected_version = expected_version
        self.current_version = current_version


class TableNotAvailableError(OrderingApplicationError):
    """O código não dá acesso a mesa nenhuma: inexistente, trocado, de mesa desativada ou de
    restaurante com o módulo desligado. A mensagem é a mesma nos quatro casos (ADR 11.4.0001).
    """

    def __init__(self) -> None:
        super().__init__("mesa indisponível; peça o QR code atual a um atendente")


class TableOrderingPausedError(OrderingApplicationError):
    """O restaurante não pode gravar agora. A mensagem não diz por quê: não é assunto do cliente."""

    def __init__(self) -> None:
        super().__init__("não é possível pedir por aqui agora; chame um atendente")


class TooManyRequestsError(OrderingApplicationError):
    """A mesa ou a origem passou do limite do minuto."""

    def __init__(self, retry_after: int) -> None:
        super().__init__("muitas requisições; espere um pouco e tente de novo")
        self.retry_after = retry_after


class OrderRequestReusedError(OrderingApplicationError):
    """A chave do envio já serviu a um pedido de conteúdo diferente."""

    def __init__(self) -> None:
        super().__init__("esta chave de envio já foi usada em outro pedido")


class ProductNotOnMenuError(OrderingError):
    """O cardápio da unidade não vende este produto; o de outro restaurante é indistinguível."""

    def __init__(self, product_id: str) -> None:
        super().__init__(f"o produto não está no cardápio: {product_id!r}")


class ProductSoldOutError(OrderingError):
    """O produto está esgotado na unidade."""

    def __init__(self, name: str) -> None:
        super().__init__(f"{name!r} está esgotado")


class DuplicateTableNameError(OrderingError):
    """A unidade já tem mesa com este nome, ativa ou não."""

    def __init__(self, name: str) -> None:
        super().__init__(f"já existe mesa com o nome {name!r} na unidade")


class TableAlreadyOpenError(OrderingError):
    """A mesa já tem atendimento aberto."""

    def __init__(self, table_id: str) -> None:
        super().__init__(f"a mesa já tem atendimento aberto: {table_id!r}")


# --- o envio ao caixa (Stage 11.5) ---


class TillSubmissionNotFoundError(OrderingApplicationError):
    """O pedido não existe na unidade, ou não era de ir ao caixa."""

    def __init__(self, order_id: str) -> None:
        super().__init__(f"pedido sem envio ao caixa: {order_id!r}")


class TillSubmissionConflictError(OrderingApplicationError):
    """O envio andou depois que esta pessoa viu a lista; ela relê e decide de novo."""

    def __init__(self) -> None:
        super().__init__("o envio deste pedido mudou; atualize a lista do caixa")
