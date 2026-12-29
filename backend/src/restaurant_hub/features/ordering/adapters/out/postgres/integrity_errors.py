"""Nome da constraint violada, para o repositório traduzir (forma do ADR 3.3.0004).

Só duas são alcançáveis por pedido legítimo: o nome repetido de mesa e o segundo atendimento
aberto. Qualquer outra sobe intacta: vesti-la de erro de negócio esconderia um defeito.
"""

from sqlalchemy.exc import IntegrityError


def violates(error: IntegrityError, constraint: str) -> bool:
    """`True` se a constraint violada é `constraint`, lida do driver e não da mensagem."""
    diag = getattr(error.orig, "diag", None)
    return getattr(diag, "constraint_name", None) == constraint
