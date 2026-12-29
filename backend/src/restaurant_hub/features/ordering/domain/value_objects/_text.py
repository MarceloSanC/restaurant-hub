"""A regra de texto comum aos campos de ordering: conteúdo, gravável, até um limite.

O texto é preservado **verbatim** (sem trim nem caixa — a regra de staff, ADR 3.1.0002). O
byte NUL é recusado porque o Postgres não o aceita em `text` (ADR 3.4.0003), e o surrogate
solto (`"\\ud800"` num JSON) porque não se codifica em UTF-8: os dois virariam erro do driver.
"""

_NUL = "\x00"


def text_defect(value: str, max_length: int) -> str | None:
    """O defeito do texto, dito como predicado ("não pode ser vazio"), ou `None`."""
    if not value.strip():
        return "não pode ser vazio"
    if _NUL in value:
        return "não pode conter o byte NUL"
    if any("\ud800" <= char <= "\udfff" for char in value):
        return "tem um caractere que não é texto válido"
    if len(value) > max_length:
        return f"passa do limite de {max_length} caracteres"
    return None
