"""Erros da camada de aplicação do BC catalog.

Duas raízes, uma por significado (ADR 3.9.0001): sob `CatalogError`, a regra que o produto
enuncia (código do PDV único no restaurante); sob `CatalogApplicationError`, o caso de uso que
não pôde ser atendido (recurso inexistente no restaurante, versão que mudou, id que colide).
Erro de invariante do domínio sobe como está.
"""

from restaurant_hub.features.catalog.domain.exceptions.errors import CatalogError
from restaurant_hub.shared.application.errors import ApplicationError


class CatalogApplicationError(ApplicationError):
    """Raiz das falhas de caso de uso de catalog que não são regra de negócio."""


class ProductNotFoundError(CatalogApplicationError):
    """Produto inexistente **no restaurante consultado**.

    O produto de outro restaurante cai aqui, com a mesma mensagem: a recusa não confirma que
    o registro alheio existe.
    """

    def __init__(self, product_id: str) -> None:
        super().__init__(f"produto não encontrado: {product_id!r}")


class ProductVersionConflictError(CatalogApplicationError):
    """A versão do produto vista pelo editor não é a gravada (ADR 9.1.0001).

    Alguém editou no meio. Quem recebe relê e refaz: gravar por cima apagaria a edição do
    outro sem que ninguém visse.
    """

    def __init__(self, expected_version: int, current_version: int) -> None:
        super().__init__(
            f"o produto mudou: versão esperada {expected_version}, versão atual {current_version}"
        )
        self.expected_version = expected_version
        self.current_version = current_version


class ProductAlreadyExistsError(CatalogApplicationError):
    """O id gerado para o produto já está em uso. A mensagem não diz por quem."""

    def __init__(self, product_id: str) -> None:
        super().__init__(f"id de produto já usado: {product_id!r}")


class PosCodeAlreadyUsedError(CatalogError):
    """O código do PDV já é de outro produto do restaurante, ativo ou não (L-PR3).

    Dois produtos com o mesmo código tornariam ambígua a venda que chega por ele.
    """

    def __init__(self, pos_code: str) -> None:
        super().__init__(f"código do PDV já usado por outro produto do restaurante: {pos_code!r}")


class InvalidPosImportError(CatalogApplicationError):
    """O pedido de importação está vazio, grande demais ou repete um código ou um produto."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"importação inválida: {reason}")


class PosNotReadyError(CatalogApplicationError):
    """O restaurante não ligou o PDV, ou as chaves precisam ser gravadas de novo."""


class PosUnavailableError(CatalogApplicationError):
    """Não deu para consultar o PDV agora; repetir depois pode resolver."""


class PosUnexpectedAnswerError(CatalogApplicationError):
    """O PDV respondeu algo que não se entende."""


class MenuItemVersionConflictError(CatalogApplicationError):
    """A versão do item de cardápio vista pelo editor não é a gravada (ADR 11.3.0001).

    `current_version` é 0 quando ninguém gravou o item ainda.
    """

    def __init__(self, expected_version: int, current_version: int) -> None:
        super().__init__(
            f"o cardápio do produto mudou: versão esperada {expected_version}, "
            f"versão atual {current_version}"
        )
        self.expected_version = expected_version
        self.current_version = current_version
