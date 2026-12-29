"""O texto que chega de fora e que o banco não guarda."""


def is_storable_text(value: str) -> bool:
    """Se o Postgres aceita o texto.

    O byte NUL ele não guarda em `text` (ADR 3.4.0003), e o surrogate solto (`"\\ud800"` num JSON)
    não se codifica em UTF-8: sem esta conferência, os dois viram erro do driver.
    """
    return not any(char == "\x00" or "\ud800" <= char <= "\udfff" for char in value)
