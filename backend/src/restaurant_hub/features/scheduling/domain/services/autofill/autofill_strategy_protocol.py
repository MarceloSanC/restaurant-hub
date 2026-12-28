"""Protocolo da estratégia de auto-preenchimento (overview §7: estratégia plugável).

Como `ValidationPolicy`, não é port: é estratégia de **domínio**, sem I/O. Um solver exato
entra aqui sem mudar quem consome (ADR 5.1.0001).
"""

from typing import Protocol

from restaurant_hub.features.scheduling.domain.services.autofill.autofill_request import (
    AutofillRequest,
)
from restaurant_hub.features.scheduling.domain.value_objects.autofill_proposal import (
    AutofillProposal,
)


class AutofillStrategy(Protocol):
    """Completa uma escala sem tocar no que já está alocado."""

    def propose(self, request: AutofillRequest) -> AutofillProposal:
        """As alocações sugeridas e as vagas que ficam abertas.

        Contrato: mesma entrada, mesma saída, qualquer que seja a ordem dos fatos, das
        preferências, do histórico e das faixas; só acrescenta; nenhuma alocação sugerida
        viola política habilitada, `block` ou `warn`; nunca passa do alvo da demanda nem
        cria exceção de função.
        """
        ...
