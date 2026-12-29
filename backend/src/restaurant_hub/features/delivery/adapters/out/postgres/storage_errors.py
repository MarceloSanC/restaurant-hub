"""Falha de gravação sem o dado da linha (L-DE5, ADR 12.1.0002).

A mensagem do Postgres para uma `CHECK` ou `NOT NULL` violada traz a linha recusada ("Failing row
contains …"), e o `hide_parameters` do engine não alcança o que vem do servidor. Num traceback não
tratado, o nome e o endereço do cliente iriam para o log.

Nenhum pedido legítimo chega aqui: o domínio recusa antes, e o id é gerado. É defeito, e responde
500 com a constraint no log, que é o que basta para achá-lo.
"""

from collections.abc import Callable

from sqlalchemy.exc import DataError, IntegrityError


class DeliveryStorageError(RuntimeError):
    """O banco recusou a linha; a mensagem só diz a operação, o tipo e a constraint."""

    def __init__(self, message: str, constraint: str | None) -> None:
        super().__init__(message)
        self.constraint = constraint


def without_row_data[T](operation: str, write: Callable[[], T]) -> T:
    """Executa a gravação e troca a falha do banco por uma sem o dado da linha.

    A troca é levantada **fora** do `except`: dentro dele, a original ficaria em `__context__`, e
    quem formatasse a cadeia a imprimiria (a forma de `deliver_invitation`, issue #175). Pelo
    mesmo motivo isto é uma função, e não um context manager: o `__exit__` roda com a original
    ainda em tratamento, e o Python a encadearia.

    Raises:
        DeliveryStorageError: o banco recusou a linha por integridade ou por valor.
    """
    try:
        return write()
    except (IntegrityError, DataError) as error:
        diag = getattr(error.orig, "diag", None)
        constraint = getattr(diag, "constraint_name", None)
        failure = f"{operation}: {type(error).__name__}, constraint {constraint}"
    raise DeliveryStorageError(failure, constraint)
