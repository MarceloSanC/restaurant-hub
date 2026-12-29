"""Port de saída: o provedor de cobrança, que serve a cartão, Pix e boleto (ADR 13.1.0003).

**O port fala de cobrança recorrente e das cobranças que ela gera**, nunca do meio de
pagamento por dentro. É o que os três têm em comum: a cada mês nasce uma cobrança com
vencimento e uma **página do provedor** em que se paga, e é lá que o cartão é digitado. Nenhum
tipo daqui tem número, validade, código ou token de cartão.

**As leis** (`tests/contract/features/billing/`):

- **L-PP1 — uma cobrança recorrente por restaurante.** `start_collection` de quem já tem uma em
  curso devolve a mesma referência e não cobra em dobro.
- **L-PP2 — valor novo só vale para cobrança futura.** As que já foram geradas ficam como estão.
- **L-PP3 — encerrar para tudo.** Nada mais é gerado, e a cobrança não paga deixa de existir;
  a paga continua na lista. Encerrar de novo não é erro.
- **L-PP4 — `PAID` é o pagamento confirmado**, mesmo que o dinheiro só fique disponível depois
  (no cartão de crédito, cerca de um mês). O acesso do restaurante não espera a liquidação.
- **L-PP5 — a cobrança tem identidade estável.** O provedor avisa o mesmo pagamento mais de uma
  vez, e por eventos diferentes; quem reage se guia por `Charge.reference`, não pelo aviso.
- **L-PP6 — referência desconhecida é `CollectionNotFoundError`.**

O port só tem o que a assinatura pede. Receber o aviso do provedor, autenticá-lo e gravar o
pagamento dele são da Stage 13.3.
"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Protocol

from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money


class PaymentMethod(StrEnum):
    """Os meios que o provedor precisa oferecer."""

    CREDIT_CARD = "credit_card"
    PIX = "pix"
    BOLETO = "boleto"


class ChargeStatus(StrEnum):
    """O que aconteceu com uma cobrança, sem o detalhe de cada meio."""

    OPEN = "open"
    OVERDUE = "overdue"
    PAID = "paid"
    # Devolvida ao pagador, por estorno ou por contestação no cartão.
    REFUNDED = "refunded"


@dataclass(frozen=True)
class Payer:
    """Quem paga: o cadastro mínimo que boleto e Pix exigem.

    Attributes:
        name: nome ou razão social.
        tax_id: CPF ou CNPJ, só dígitos.
        email: para onde o provedor manda a cobrança.
    """

    name: str
    tax_id: str
    email: str


@dataclass(frozen=True)
class CollectionRequest:
    """O pedido de cobrança mensal de um restaurante.

    Attributes:
        tenant_id: o restaurante, que é a referência nossa no provedor.
        payer: quem paga.
        amount: o valor de cada mês.
        first_due_on: o primeiro vencimento; os seguintes são mensais.
        method: o meio escolhido, ou `None` para escolher na página, a cada cobrança.
    """

    tenant_id: TenantId
    payer: Payer
    amount: Money
    first_due_on: date
    method: PaymentMethod | None = None


@dataclass(frozen=True)
class Charge:
    """Uma cobrança gerada pelo provedor.

    Attributes:
        reference: a identidade dela no provedor (L-PP5).
        due_on: o vencimento.
        amount: o valor cobrado.
        status: o que aconteceu com ela.
        payment_page_url: a página do provedor em que se paga, por qualquer meio aceito.
        paid_on: o dia do pagamento; `None` enquanto não foi paga.
    """

    reference: str
    due_on: date
    amount: Money
    status: ChargeStatus
    payment_page_url: str
    paid_on: date | None = None


class PaymentProvider(Protocol):
    """A cobrança recorrente no provedor."""

    def start_collection(self, request: CollectionRequest) -> str:
        """Começa a cobrar e devolve a referência da cobrança recorrente (L-PP1)."""
        ...

    def change_amount(self, reference: str, amount: Money) -> None:
        """Troca o valor das próximas cobranças (L-PP2).

        Raises:
            CollectionNotFoundError: referência desconhecida (L-PP6).
        """
        ...

    def stop_collection(self, reference: str) -> None:
        """Encerra a cobrança recorrente (L-PP3).

        Raises:
            CollectionNotFoundError: referência desconhecida (L-PP6).
        """
        ...

    def list_charges(self, reference: str) -> tuple[Charge, ...]:
        """As cobranças geradas, por vencimento; é também como se confere um aviso perdido.

        Raises:
            CollectionNotFoundError: referência desconhecida (L-PP6).
        """
        ...
