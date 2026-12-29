"""Exceções de domínio do bounded context catalog.

Todas herdam de `CatalogError` (sobre `DomainError`, de `shared/domain`) e nomeiam uma regra
do domínio violada (ADR 3.9.0001). O que cada uma vira para quem chamou é decidido pelo
adapter de entrada.
"""

from restaurant_hub.shared.domain.exceptions.base import DomainError


class CatalogError(DomainError):
    """Erro de negócio do bounded context catalog."""


class InvalidIdentifierError(CatalogError):
    """Identificador vazio, só-whitespace ou com o byte NUL."""

    def __init__(self, entity: str) -> None:
        super().__init__(f"identificador de {entity} inválido")


class InvalidProductNameError(CatalogError):
    """Nome de produto fora do que o domínio aceita (vazio, NUL ou longo demais)."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"nome do produto {reason}")


class InvalidProductGroupError(CatalogError):
    """Grupo de produto fora do que o domínio aceita. "Sem grupo" é `None`, nunca vazio."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"grupo do produto {reason}")


class InvalidPosCodeError(CatalogError):
    """Código no PDV fora do que o domínio aceita. "Sem código" é `None`, nunca vazio."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"código do produto no PDV {reason}")


class InvalidProductVersionError(CatalogError):
    """Versão de produto que não é inteiro maior ou igual a 1."""

    def __init__(self, value: object) -> None:
        super().__init__(f"versão do produto inválida: {value!r}")


class InvalidPriceError(CatalogError):
    """Preço fora do que o domínio aceita. "Sem preço" é `None`, nunca zero."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"preço do produto {reason}")


class InvalidMenuDescriptionError(CatalogError):
    """Descrição de cardápio fora do aceito. "Sem descrição" é `None`, nunca vazio."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"descrição do cardápio {reason}")


class InvalidMenuPositionError(CatalogError):
    """Ordem no cardápio fora da faixa."""

    def __init__(self, maximum: int) -> None:
        super().__init__(f"ordem no cardápio vai de 0 a {maximum}")


class InvalidMenuItemVersionError(CatalogError):
    """Versão de item de cardápio negativa."""

    def __init__(self, value: object) -> None:
        super().__init__(f"versão do item de cardápio inválida: {value!r}")
