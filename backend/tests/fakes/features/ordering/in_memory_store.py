"""O que os fakes de repositório de ordering partilham: as coleções, como no Postgres.

Os três ports olham uns para os outros (a mesa sabe se está ocupada, o atendimento conta os seus
pedidos), então cada fake recebe a mesma loja.
"""

from dataclasses import dataclass, field

from restaurant_hub.features.ordering.application.errors import (
    DiningTableNotFoundError,
    TableServiceNotFoundError,
)
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.entities.order import Order
from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.entities.till_submission import TillSubmission


@dataclass
class InMemoryStore:
    """Mesas, atendimentos e pedidos por id; os envios ao caixa, pelo id do pedido."""

    tables: dict[str, DiningTable] = field(default_factory=dict)
    services: dict[str, TableService] = field(default_factory=dict)
    orders: dict[str, Order] = field(default_factory=dict)
    submissions: dict[str, TillSubmission] = field(default_factory=dict)

    def table(self, tenant_id: str, unit_id: str, table_id: str) -> DiningTable:
        """A mesa da unidade, ou `DiningTableNotFoundError`."""
        found = self.tables.get(table_id)
        if found is None or (found.tenant_id, found.unit_id) != (tenant_id, unit_id):
            raise DiningTableNotFoundError(table_id)
        return found

    def service(self, tenant_id: str, unit_id: str, service_id: str) -> TableService:
        """O atendimento da unidade, ou `TableServiceNotFoundError`."""
        found = self.services.get(service_id)
        if found is None or (found.tenant_id, found.unit_id) != (tenant_id, unit_id):
            raise TableServiceNotFoundError(service_id)
        return found

    def is_occupied(self, table_id: str) -> bool:
        """True se a mesa tem atendimento aberto."""
        return any(s.table_id == table_id and s.is_open for s in self.services.values())
