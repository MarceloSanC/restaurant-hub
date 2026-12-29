"""Nome da constraint violada, para o repositório traduzir (forma do ADR 3.3.0004).

Só as duas unicidades do vínculo são alcançáveis por pedido legítimo. Qualquer outra sobe
intacta: vesti-la de erro de negócio esconderia um defeito.
"""

from sqlalchemy.exc import IntegrityError


def violated_constraint(error: IntegrityError) -> str | None:
    """O nome da constraint, lido do driver e não da mensagem."""
    diag = getattr(error.orig, "diag", None)
    name = getattr(diag, "constraint_name", None)
    return name if isinstance(name, str) else None
