"""A porta de entrada de quem não tem login: do código da mesa à mesa (ADR 11.4.0001).

É a primeira instrução de todo use case do cliente, no lugar do `AccessGuard` dos da equipe. O
restaurante e a unidade saem da mesa gravada, nunca do pedido.
"""

from dataclasses import dataclass

from restaurant_hub.features.ordering.application.dtos.commands import TableCredential
from restaurant_hub.features.ordering.application.errors import (
    TableNotAvailableError,
    TableOrderingPausedError,
    TooManyRequestsError,
)
from restaurant_hub.features.ordering.application.ports.out.dining_table_repository import (
    DiningTableRepository,
)
from restaurant_hub.features.ordering.application.ports.out.module_switch import ModuleSwitch
from restaurant_hub.features.ordering.application.ports.out.write_permit import WritePermit
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.exceptions.errors import InvalidTableCodeError
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode
from restaurant_hub.shared.application.ports.out.request_limiter import RequestLimiter


@dataclass(frozen=True)
class PublicLimits:
    """Quantas requisições sem login cabem num minuto; os números vêm da configuração.

    Attributes:
        per_origin: de um mesmo endereço de rede, que é o do restaurante inteiro no wi-fi dele, só
            com código que abre uma mesa.
        refused_per_origin: do mesmo endereço, com código que não abre nenhuma.
        per_table: de uma mesma mesa, somados os celulares nela.
        orders_per_table: pedidos enviados de uma mesma mesa, também os recusados.
    """

    per_origin: int
    refused_per_origin: int
    per_table: int
    orders_per_table: int


class TableAccess:
    """Resolve o código da mesa e conta a requisição pelo que o código abriu."""

    def __init__(
        self,
        tables: DiningTableRepository,
        modules: ModuleSwitch,
        permit: WritePermit,
        limiter: RequestLimiter,
        limits: PublicLimits,
    ) -> None:
        self._tables = tables
        self._modules = modules
        self._permit = permit
        self._limiter = limiter
        self._limits = limits

    def admit(self, credential: TableCredential, *, placing: bool = False) -> DiningTable:
        """A mesa do código, se ela atende agora.

        O código que não abre nada gasta um limite só dele: o wi-fi do restaurante é uma origem só,
        e um aparelho sorteando códigos não pode parar as mesas (issue #440). A contagem é da
        origem, nunca do código inventado. A mesa é contada antes da origem, para que a insistência
        numa mesa também não gaste o limite das outras.

        Raises:
            TooManyRequestsError: a origem ou a mesa passou do limite do minuto.
            TableNotAvailableError: código que não é de nenhuma mesa em uso, ou restaurante com o
                módulo desligado. Um erro só, sem dizer qual.
            TableOrderingPausedError: só no envio, o restaurante não pode gravar hoje.
        """
        table = self._serving(credential.code)
        if table is None:
            self._count(f"refused:{credential.origin}", self._limits.refused_per_origin)
            raise TableNotAvailableError
        self._count(f"table:{table.id}", self._limits.per_table)
        self._count(f"origin:{credential.origin}", self._limits.per_origin)
        if placing:
            self._count(f"orders:{table.id}", self._limits.orders_per_table)
            if not self._permit.accepts_writes(table.tenant_id):
                raise TableOrderingPausedError
        return table

    def _serving(self, code: str) -> DiningTable | None:
        """A mesa do código, se está em uso e o módulo está ligado; `None` não diz o que faltou."""
        try:
            table = self._tables.find_by_code(TableCode(code))
        except InvalidTableCodeError:
            return None
        if table is None or not table.active:
            return None
        return table if self._modules.is_ordering_enabled(table.tenant_id) else None

    def _count(self, key: str, limit: int) -> None:
        retry_after = self._limiter.hit(key, limit=limit)
        if retry_after is not None:
            raise TooManyRequestsError(retry_after)
