"""Erros da camada de aplicação do BC inventory.

Duas raízes, uma por significado (ADR 3.9.0001): regra de negócio que só o conjunto gravado
revela descende de `InventoryError`; recurso inexistente e pedido malformado, de
`InventoryApplicationError`.
"""

from datetime import date
from enum import StrEnum

from restaurant_hub.features.inventory.application.ports.out.product_read_port import ProductRecord
from restaurant_hub.features.inventory.domain.exceptions.errors import InventoryError
from restaurant_hub.features.inventory.domain.value_objects.identifiers import ProductId
from restaurant_hub.shared.application.errors import ApplicationError


class InventoryApplicationError(ApplicationError):
    """Raiz das falhas de caso de uso de estoque que não são regra de negócio."""


class IngredientNotFoundError(InventoryApplicationError):
    """Insumo inexistente no restaurante; o de outro restaurante é indistinguível."""

    def __init__(self, ingredient_id: str) -> None:
        super().__init__(f"insumo não encontrado: {ingredient_id!r}")


class StockEntryNotFoundError(InventoryApplicationError):
    """Lançamento inexistente no livro do insumo naquela unidade."""

    def __init__(self, number: int) -> None:
        super().__init__(f"lançamento não encontrado: {number}")


class EntryRequestReusedError(InventoryApplicationError):
    """A chave do envio já serviu a um lançamento de conteúdo diferente neste livro."""

    def __init__(self) -> None:
        super().__init__("esta chave de envio já foi usada em outro lançamento")


class InvalidStockRequestError(InventoryApplicationError):
    """Pedido malformado: recorte do histórico fora da faixa."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"pedido de estoque inválido: {reason}")


class DuplicateIngredientNameError(InventoryError):
    """Já existe insumo com este nome no restaurante."""

    def __init__(self, name: str) -> None:
        super().__init__(f"já existe insumo com o nome {name!r}")


class IngredientInUseError(InventoryError):
    """Insumo com lançamento em alguma unidade não se apaga: o histórico ficaria sem dono."""

    def __init__(self, ingredient_id: str) -> None:
        super().__init__(f"insumo com lançamentos não pode ser apagado: {ingredient_id!r}")


# --- nota de compra (Stages 9.3 e 9.4) -------------------------------------------------------


class InvoiceTooLargeError(InventoryApplicationError):
    """O arquivo passa do tamanho que uma nota pode ter; nada dele foi lido."""

    def __init__(self, limit: int) -> None:
        super().__init__(f"o arquivo da nota passa de {limit} bytes")


class UnreadableInvoiceError(InventoryApplicationError):
    """O arquivo não é o XML de uma NF-e autorizada, ou traz construção proibida."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"não foi possível ler a nota: {reason}")


class InvoiceRefusal(StrEnum):
    """Por que uma NF-e legível não dá entrada. O cliente decide por ele o que dizer."""

    UNSUPPORTED_LAYOUT = "unsupported_layout"
    CONSUMER_RECEIPT = "consumer_receipt"
    OTHER_DOCUMENT = "other_document"
    TEST_ENVIRONMENT = "test_environment"
    CANCELED = "canceled"
    NOT_AUTHORIZED = "not_authorized"
    COMPLEMENT = "complement"
    ADJUSTMENT = "adjustment"
    RETURN = "return"
    OTHER_PURPOSE = "other_purpose"
    INBOUND = "inbound"


class InvoiceNotAcceptedError(InventoryApplicationError):
    """NF-e legível que não é compra de mercadoria com valor fiscal.

    Attributes:
        reason: o motivo, em valor estável; a frase da mensagem pode mudar.
    """

    def __init__(self, reason: InvoiceRefusal, explanation: str) -> None:
        super().__init__(f"a nota não dá entrada no estoque: {explanation}")
        self.reason = reason


class InvoiceNotFoundError(InventoryApplicationError):
    """Nota inexistente na unidade; a de outra unidade é indistinguível."""

    def __init__(self, invoice_id: str) -> None:
        super().__init__(f"nota não encontrada: {invoice_id!r}")


class InvoiceAlreadyReceivedError(InventoryError):
    """A mesma nota já está no estoque do restaurante, nesta unidade ou em outra."""

    def __init__(self, access_key: str) -> None:
        super().__init__(f"esta nota já deu entrada no estoque do restaurante: {access_key}")


class InvoiceItemsPendingError(InventoryError):
    """Há item sem ligação que sirva e sem a marca "não é estoque"; a nota não entra pela metade."""

    def __init__(self, item_numbers: list[int]) -> None:
        items = ", ".join(str(number) for number in item_numbers)
        super().__init__(
            "ligue os itens pendentes a um insumo, ou marque-os como fora do estoque, antes de dar "
            f"entrada: {items}"
        )


# Stage 9.5 — ficha técnica.


class ProductNotFoundError(InventoryApplicationError):
    """Produto inexistente no restaurante; o de outro restaurante é indistinguível."""

    def __init__(self, product_id: str) -> None:
        super().__init__(f"produto não encontrado: {product_id!r}")


class RecipeVersionConflictError(InventoryApplicationError):
    """A ficha gravada não é a que o editor viu; quem recebe relê e refaz."""

    def __init__(self, expected_version: int, current_version: int) -> None:
        super().__init__(
            f"a ficha técnica mudou: versão esperada {expected_version}, "
            f"versão atual {current_version}"
        )
        self.expected_version = expected_version
        self.current_version = current_version


class IngredientInRecipeError(InventoryError):
    """Insumo usado em ficha técnica não se apaga: a ficha perderia um item sem ninguém ver.

    Attributes:
        product_ids: os produtos cuja ficha o usa, como o repositório os conhece.
        products: os mesmos, com nome, quando o use case já os leu de catalog.
    """

    def __init__(
        self,
        ingredient_id: str,
        product_ids: frozenset[ProductId],
        products: tuple[ProductRecord, ...] = (),
    ) -> None:
        super().__init__(f"insumo usado em ficha técnica não pode ser apagado: {ingredient_id!r}")
        self.product_ids = product_ids
        self.products = products


# Stage 9.6 — baixa pela venda do dia.


class SalesDayNotImportedError(InventoryApplicationError):
    """Ninguém importou a venda do dia; diferente do dia importado sem venda."""

    def __init__(self, day: date) -> None:
        super().__init__(f"a venda de {day.isoformat()} não foi importada nesta unidade")


class UnitTimezoneUnavailableError(InventoryApplicationError):
    """A unidade não tem um fuso que este processo saiba usar."""

    def __init__(self, unit_id: str) -> None:
        super().__init__(f"fuso da unidade indisponível: {unit_id!r}")
