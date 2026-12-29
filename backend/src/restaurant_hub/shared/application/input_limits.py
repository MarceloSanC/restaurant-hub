"""Os tetos do que chega de fora, iguais em todo BC (ADR 0.0.0041).

São da **entrada**: quem lê o que já está gravado não os confere, e um valor anterior ao teto
continua legível. O texto livre (nome, observação) tem o teto no domínio do BC dele,
que diz o motivo da recusa; aqui ficam os que nenhum domínio explica melhor.
"""

from typing import Final

MAX_ID_LENGTH: Final = 200
"""Identificador, nosso ou de outro sistema. Os nossos têm 36 caracteres."""

MAX_WORD_LENGTH: Final = 60
"""Valor de um conjunto fechado (papel, modo, dia da semana), que o domínio ainda confere."""

MAX_MEASURE_LENGTH: Final = 500
"""Número em texto que devolvemos e recebemos de volta, com as casas que tiver."""

MAX_SECRET_LENGTH: Final = 4096
"""Senha ou token apresentado. A senha **nova** tem teto menor, do domínio."""

MAX_LIST_ITEMS: Final = 1000
"""Itens de uma lista. Alguns BCs têm um teto menor, do domínio."""
