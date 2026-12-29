"""Commands do BC pos. Todos levam o ator: o use case autoriza de novo."""

from dataclasses import dataclass, field
from datetime import date

from restaurant_hub.features.pos.application.ports.out.access_guard import Actor
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId


@dataclass(frozen=True)
class ImportSalesFileCommand:
    """Gravar a venda dos dias de um arquivo no modelo do Restaurant Hub.

    Attributes:
        content: os bytes do arquivo, como o navegador os enviou; fora do `repr`.
    """

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    content: bytes = field(repr=False)


@dataclass(frozen=True)
class SavePosCredentialsCommand:
    """Gravar as chaves do PDV do restaurante; o `repr` não as mostra."""

    actor: Actor
    tenant_id: TenantId
    access_key: str = field(repr=False)
    secret_key: str = field(repr=False)


@dataclass(frozen=True)
class DeletePosCredentialsCommand:
    """Apagar as chaves do PDV do restaurante."""

    actor: Actor
    tenant_id: TenantId


@dataclass(frozen=True)
class LinkUnitShopCommand:
    """Ligar a unidade a uma loja da conta do PDV."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    shop_id: str


@dataclass(frozen=True)
class UnlinkUnitShopCommand:
    """Desfazer a ligação da unidade com a loja."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId


@dataclass(frozen=True)
class SyncSalesCommand:
    """Buscar no PDV a venda da unidade, de `first_day` a `last_day`, inclusive."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    first_day: date
    last_day: date


@dataclass(frozen=True)
class SyncRecentSalesCommand:
    """Buscar no PDV a última semana encerrada da unidade; é o pedido do comando agendado."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
