"""O envio repetido da entrada e da perda: a mesma chave só vale para o mesmo conteúdo."""

from restaurant_hub.features.inventory.application.errors import EntryRequestReusedError
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind, StockEntry
from restaurant_hub.features.inventory.domain.value_objects.measure import Quantity


def refuse_reused_key(
    entry: StockEntry, kind: EntryKind, quantity: Quantity, note: str | None
) -> None:
    """Confere que `entry`, novo ou repetido, é o que este envio pediu (L-SE8).

    O autor e o instante ficam de fora: são os do primeiro envio.

    Raises:
        EntryRequestReusedError: a chave já serviu a outro tipo, quantidade ou observação.
    """
    if (entry.kind, abs(entry.delta), entry.stamp.note) != (kind, quantity.amount, note):
        raise EntryRequestReusedError
