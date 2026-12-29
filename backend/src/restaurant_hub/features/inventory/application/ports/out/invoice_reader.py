"""Port de saída: a leitura do arquivo da nota de compra.

**As leis** (testadas contra o adapter, com arquivos fictícios):

- **L-IR1 — o arquivo é hostil.** Acima de `MAX_INVOICE_BYTES` ele é recusado antes do parser;
  `DOCTYPE`, entidade e referência externa são recusados, e nunca resolvidos. Nenhum conteúdo
  levanta exceção fora das declaradas.
- **L-IR2 — só nota que dá entrada**: NF-e modelo 55, autorizada, em produção, de saída do
  fornecedor e de finalidade normal. As outras são `InvoiceNotAcceptedError`, com um
  `InvoiceRefusal` por motivo.
- **L-IR3 — quantidade e valor são exatos**: `Decimal` lido do texto, sem ponto flutuante.
- **L-IR4 — campo desconhecido é ignorado**: o leiaute ganha campos, e isso não quebra a leitura.
- **L-IR5 — a assinatura digital não é conferida**: quem sobe a nota já pode lançar entrada à mão.
"""

from typing import Final, Protocol

from restaurant_hub.features.inventory.domain.value_objects.invoice import PurchaseInvoice

# O dobro do teto de 500 KB que a SEFAZ impõe à mensagem (MOC 7.0, Anexo I, regra B01): folga
# para o protocolo e para indentação, sem dar a um arquivo forjado muito com que trabalhar.
MAX_INVOICE_BYTES: Final = 1024 * 1024


class InvoiceReader(Protocol):
    """Lê o arquivo da nota de compra."""

    def read(self, content: bytes) -> PurchaseInvoice:
        """A nota contida no arquivo.

        Raises:
            InvoiceTooLargeError: passa de `MAX_INVOICE_BYTES`.
            UnreadableInvoiceError: não é o XML de uma NF-e autorizada, ou é malicioso.
            InvoiceNotAcceptedError: é NF-e, mas não de compra com valor fiscal.
            InvalidInvoiceError: um dado está fora do que a NF-e admite.
        """
        ...
