"""Nome da constraint violada, para o repositório traduzir (forma do ADR 3.3.0004).

Só cinco constraints são alcançáveis por pedido legítimo, e cada repositório compara o nome na
operação em curso: o nome repetido de insumo; a FK do lançamento, que responde dos dois lados —
ao apagar insumo com histórico e ao lançar em insumo que acabou de ser apagado; a FK da ligação
de item de fornecedor, pelo mesmo motivo; a chave de acesso de nota que já está no estoque; e a
FK do item da ficha técnica, ao apagar insumo que está em alguma. A Stage 9.7 acrescenta a sexta: a
FK do ponto de reposição, ao definir o ponto de um insumo que acabou de ser apagado.
Qualquer outra sobe intacta: vesti-la de erro de negócio esconderia um defeito.
"""

from sqlalchemy.exc import IntegrityError


def violates(error: IntegrityError, constraint: str) -> bool:
    """`True` se a constraint violada é `constraint`, lida do driver e não da mensagem."""
    diag = getattr(error.orig, "diag", None)
    return getattr(diag, "constraint_name", None) == constraint
