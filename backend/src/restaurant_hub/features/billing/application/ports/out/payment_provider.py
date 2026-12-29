"""Port de saída: o provedor de cobrança, que serve a cartão, Pix e boleto (ADR 13.3.0001).

**Uma cobrança avulsa por período**, pedida quando o dono quer pagar. Ela tem vencimento e uma
**página do provedor** em que se paga, e é lá que o cartão é digitado. Nenhum tipo daqui tem
número, validade, código ou token de cartão.

**As leis** (`tests/contract/features/billing/`):

- **L-PP1 — a referência nossa não se cobra duas vezes.** `issue_charge` com uma referência que o
  provedor já conhece devolve a cobrança que existe.
- **L-PP2 — o pagador é um por restaurante e documento.** Registrá-lo de novo devolve a mesma
  referência, com o nome e o e-mail atualizados.
- **L-PP3 — cancelar tira a cobrança não paga de circulação.** Cancelar de novo, ou cancelar a
  que o provedor não conhece, não é erro.
- **L-PP4 — `PAID` é o pagamento confirmado**, mesmo que o dinheiro só fique disponível depois
  (no cartão de crédito, cerca de um mês). O acesso do restaurante não espera a liquidação.
- **L-PP5 — `find_charge` traz o estado de agora**, não a história: é o que torna a ordem dos
  avisos irrelevante. Cobrança desconhecida, ou que não é nossa, é `None`.
- **L-PP6 — duas falhas.** `PaymentProviderUnavailableError` quando não se sabe o que aconteceu, e
  tentar depois é seguro; `ChargeRefusedError` quando o provedor recusou o pedido.
"""

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from typing import Protocol

from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.payment_method import PaymentMethod


class ChargeStatus(StrEnum):
    """O que aconteceu com uma cobrança, sem o detalhe de cada meio."""

    OPEN = "open"
    OVERDUE = "overdue"
    PAID = "paid"
    # Devolvida ao pagador, ou a caminho disso: estorno ou contestação no cartão.
    REFUNDED = "refunded"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class Payer:
    """Quem paga: o cadastro mínimo que boleto e Pix exigem. Passa por aqui e não é gravado.

    Attributes:
        name: nome ou razão social.
        tax_id: CPF ou CNPJ, sem pontuação.
        email: para onde o provedor manda a cobrança.
    """

    name: str = field(repr=False)
    tax_id: str = field(repr=False)
    email: str = field(repr=False)


@dataclass(frozen=True)
class ChargeRequest:
    """O pedido de uma cobrança.

    Attributes:
        reference: a nossa referência, que o provedor devolve com a cobrança (L-PP1).
        payer_reference: quem paga, como `register_payer` devolveu.
        amount: o valor.
        due_on: o vencimento.
        method: o meio escolhido.
    """

    reference: str
    payer_reference: str
    amount: Money
    due_on: date
    method: PaymentMethod


@dataclass(frozen=True)
class Charge:
    """Uma cobrança no provedor, como está agora.

    Attributes:
        reference: a nossa referência.
        provider_reference: a identidade dela no provedor.
        status: o que aconteceu com ela.
        amount: o valor cobrado.
        due_on: o vencimento.
        payment_page_url: a página do provedor em que se paga; `None` se ele não a informou.
        paid_on: o dia do pagamento; `None` se não foi paga ou se o provedor não diz.
    """

    reference: str
    provider_reference: str
    status: ChargeStatus
    amount: Money
    due_on: date
    payment_page_url: str | None
    paid_on: date | None = None


class PaymentProvider(Protocol):
    """As cobranças no provedor. Todo método pode levantar as falhas de L-PP6."""

    def register_payer(self, tenant_id: TenantId, payer: Payer) -> str:
        """Cadastra ou atualiza quem paga e devolve a referência dele (L-PP2)."""
        ...

    def issue_charge(self, request: ChargeRequest) -> Charge:
        """Cria a cobrança, ou devolve a que já tem esta referência (L-PP1)."""
        ...

    def find_charge(self, provider_reference: str) -> Charge | None:
        """A cobrança como está agora, pela identidade no provedor (L-PP5)."""
        ...

    def cancel_charge(self, provider_reference: str) -> None:
        """Tira de circulação a cobrança não paga (L-PP3)."""
        ...
