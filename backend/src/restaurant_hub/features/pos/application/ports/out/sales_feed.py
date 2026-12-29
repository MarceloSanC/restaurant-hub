"""Port de saída: o PDV do restaurante, lido em termos nossos (Stage 10.2, ADR 10.2.0001).

Nada aqui é do Eyemobile: outro PDV é outro adapter. O port só lê; nada é gravado no PDV.

**As leis** (suíte de contrato, contra o fake e o adapter do Eyemobile):

- **L-FD1 — o intervalo vem inteiro**: `read_sales` devolve um item por dia entre `first` e `last`,
  inclusive, em ordem. O dia sem venda vem vazio.
- **L-FD2 — o dia é o da abertura do turno do caixa**: a venda de 1h da manhã é do dia anterior.
- **L-FD3 — um produto por código**, com a quantidade e o valor somados. A venda cancelada e a de
  outra loja não entram.
- **L-FD4 — tudo ou erro**: a leitura que falha no meio levanta, e nunca devolve parte.
- **L-FD5 — nada do cliente final** sai daqui, nem no erro; e a chave não aparece em mensagem.
- **L-FD6 — loja que não existe na conta é `SalesFeedShopNotFoundError`**, e não dias sem venda.
"""

from dataclasses import dataclass
from datetime import date, tzinfo
from typing import Protocol

from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from restaurant_hub.features.pos.domain.value_objects.sold_product import SoldProduct


@dataclass(frozen=True)
class FeedShop:
    """Uma loja da conta do restaurante no PDV."""

    shop_id: str
    name: str
    active: bool


@dataclass(frozen=True)
class FeedProduct:
    """Um produto do cadastro do PDV; `code` é o mesmo que a venda traz."""

    code: str
    name: str
    active: bool


@dataclass(frozen=True)
class FeedDay:
    """O que a loja vendeu num dia do caixa."""

    day: date
    products: tuple[SoldProduct, ...]


@dataclass(frozen=True)
class FeedSales:
    """A venda de um intervalo de dias.

    Attributes:
        days: um item por dia do intervalo (L-FD1).
        refund_count: devoluções do intervalo. **Não são descontadas**: não se sabe como o PDV as
            relaciona à venda.
        unmatched_sale_count: vendas em que a soma dos itens difere do total cobrado.
    """

    days: tuple[FeedDay, ...]
    refund_count: int
    unmatched_sale_count: int


class SalesFeed(Protocol):
    """Lê o PDV com as chaves do restaurante.

    Todo método levanta `SalesFeedCredentialsRefusedError`, `SalesFeedBusyError`,
    `SalesFeedUnavailableError` ou `SalesFeedUnexpectedAnswerError`.
    """

    def list_shops(self, credentials: PosCredentials) -> tuple[FeedShop, ...]:
        """As lojas da conta."""
        ...

    def list_products(self, credentials: PosCredentials) -> tuple[FeedProduct, ...]:
        """Os produtos do cadastro (a importação para o `catalog` é a Stage 10.5)."""
        ...

    def read_sales(
        self,
        credentials: PosCredentials,
        shop_id: str,
        first: date,
        last: date,
        timezone: tzinfo,
    ) -> FeedSales:
        """A venda da loja de `first` a `last`, no fuso da unidade (L-FD1 a L-FD4).

        Raises:
            SalesFeedShopNotFoundError: a loja não existe na conta (L-FD6).
        """
        ...
