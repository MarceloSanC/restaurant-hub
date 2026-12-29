"""Exceções de domínio do BC pos."""

from restaurant_hub.shared.domain.exceptions.base import DomainError


class PosError(DomainError):
    """Raiz das violações de regra de venda do PDV."""


class InvalidIdentifierError(PosError):
    """Identificador vazio, só-espaço ou com o byte NUL."""

    def __init__(self, entity: str) -> None:
        super().__init__(f"identificador de {entity} inválido")


class InvalidSaleValueError(PosError):
    """Código, nome, quantidade ou valor que uma venda não pode ter.

    Attributes:
        reason: o defeito como predicado ("não pode ser vazio"), sem repetir o valor recusado:
            quem lê o arquivo o devolve junto da linha e da coluna.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(f"valor de venda inválido: {reason}")
        self.reason = reason


class InvalidSalesDayError(PosError):
    """O dia de venda não fecha: data fora da faixa, produto repetido ou autoria ausente."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"dia de venda inválido: {reason}")


class InvalidPosCredentialsError(PosError):
    """A chave do PDV não tem a forma de uma chave. A mensagem nunca traz o valor."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"chave do PDV inválida: {reason}")
