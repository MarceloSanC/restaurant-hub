"""Port de saída: para onde vai o aviso de estoque de uma unidade.

Quem liga o aviso é uma conta; o e-mail dela, o nome da unidade e o acesso de hoje são de identity.

**As leis** (contra o fake e contra o adapter):

- **L-AA1** — só entra conta ativa do restaurante que **ainda** alcança o estoque da unidade: quem
  mudou de papel ou saiu da unidade para de receber sem ninguém desligar nada.
- **L-AA2** — só entra conta entre as pedidas.
- **L-AA3** — unidade inexistente ou de outro restaurante é `None`.

Só lê. A falha da leitura sobe como é: quem decide o que fazer com ela é quem avisa.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


@dataclass(frozen=True)
class AlertAudience:
    """O nome da unidade e o e-mail de cada conta que pode receber o aviso (`user_id` → e-mail)."""

    unit_name: str
    emails: Mapping[str, str]


class AlertAudienceDirectory(Protocol):
    """A unidade e os destinatários, lidos do dono deles."""

    def audience_of(
        self, tenant_id: TenantId, unit_id: UnitId, user_ids: frozenset[str]
    ) -> AlertAudience | None:
        """Os destinatários entre `user_ids` (L-AA1 a L-AA3)."""
        ...
