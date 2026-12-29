"""Port de saída: se o restaurante pode gravar hoje.

Só o pedido sem login o consulta: ali o restaurante vem da mesa, e não de um token, e o ponto
único da API não o conhece (ADR 13.4.0001). As rotas da equipe já passam por esse ponto.
"""

from typing import Protocol

from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId


class WritePermit(Protocol):
    """A situação do restaurante na plataforma, reduzida ao que ordering precisa saber."""

    def accepts_writes(self, tenant_id: TenantId) -> bool:
        """`False` se o restaurante só consulta; na dúvida, `True`."""
        ...
