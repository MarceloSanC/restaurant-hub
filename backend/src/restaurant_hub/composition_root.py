"""Composition Root — o ponto de montagem da aplicação (ADR 0.0.0042).

Aqui se lê a ordem em que os bounded contexts são montados e o que cada um lê do outro. A montagem
de cada um mora em `composition/<módulo>.py`, o único arquivo que conhece os adapters dele. Módulo
novo entra com o arquivo próprio e, aqui, uma linha em cada um destes lugares: o contêiner,
`wire_dependencies` e `build_http_wiring`.

Este arquivo não importa feature nenhuma. Quem garante a divisão é o `scripts/check_layout.py`
(regra 6) e o contrato `adapters-wired-by-composition` do `.importlinter`.

`shared/infrastructure/http/app.py` importa este módulo, e a cadeia
`shared → composition_root → composition → features.adapters` é a exceção declarada em LAYOUT §6: a
supressão do contrato `shared-independence` é só desse par.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, FastAPI
from sqlalchemy import Engine

from restaurant_hub.composition.billing import (
    BillingDependencies,
    wire_billing,
    wire_billing_http,
)
from restaurant_hub.composition.catalog import (
    CatalogDependencies,
    wire_catalog,
    wire_catalog_http,
)
from restaurant_hub.composition.common import wire_common
from restaurant_hub.composition.delivery import (
    DeliveryDependencies,
    wire_delivery,
    wire_delivery_http,
)
from restaurant_hub.composition.hub import HubDependencies, wire_hub, wire_hub_http
from restaurant_hub.composition.identity import (
    IdentityDependencies,
    wire_identity,
    wire_identity_command,
    wire_identity_http,
)
from restaurant_hub.composition.inventory import (
    InventoryDependencies,
    wire_inventory,
    wire_inventory_http,
)
from restaurant_hub.composition.ordering import (
    OrderingDependencies,
    SendTableOrdersJob,
    wire_ordering,
    wire_ordering_command,
    wire_ordering_http,
)
from restaurant_hub.composition.pos import (
    PosDependencies,
    SalesSyncJob,
    wire_pos,
    wire_pos_command,
    wire_pos_http,
)
from restaurant_hub.composition.scheduling import (
    SchedulingDependencies,
    wire_scheduling,
    wire_scheduling_http,
    wire_scheduling_usage,
)
from restaurant_hub.composition.staff import StaffDependencies, wire_staff, wire_staff_http
from restaurant_hub.composition.timeclock import (
    TimeclockDependencies,
    TimeRecordSyncJob,
    wire_timeclock,
    wire_timeclock_command,
    wire_timeclock_http,
    wire_timeclock_usage,
)
from restaurant_hub.shared.application.ports.out.email_sender import EmailSender
from restaurant_hub.shared.infrastructure.config.settings import Settings, get_settings
from restaurant_hub.shared.infrastructure.database.connection import build_engine
from restaurant_hub.shared.infrastructure.database.health_check import DatabaseHealthCheck
from restaurant_hub.shared.infrastructure.email.refusing_sender import RefusingSender
from restaurant_hub.shared.infrastructure.http.write_gate import WriteGate


@dataclass
class ApplicationDependencies:
    """Contêiner com as dependências montadas e prontas para uso, agrupadas por módulo.

    O de cada módulo expõe **use cases**, não repositórios, e o tipo é a classe do use case, não
    um port: use case é código nosso, e o que precisa ser abstrato é o que ele consome. A exceção
    é o guard de cada módulo, anotado com o port, porque é ele próprio o consumido pela borda.
    """

    identity: IdentityDependencies
    staff: StaffDependencies
    scheduling: SchedulingDependencies
    pos: PosDependencies
    catalog: CatalogDependencies
    inventory: InventoryDependencies
    billing: BillingDependencies
    ordering: OrderingDependencies
    timeclock: TimeclockDependencies
    hub: HubDependencies
    delivery: DeliveryDependencies
    # A sonda do `GET /health`, com `Engine` próprio (ADR 0.0.0033).
    database_health_check: DatabaseHealthCheck


@dataclass
class CommandDependencies:
    """O que os comandos sem usuário rodam (`restaurant_hub/cli.py`, ADR 10.4.0001).

    Separado de `ApplicationDependencies`, que a borda HTTP recebe: aqui há ator de sistema
    (ADR 0.0.0037 §6).
    """

    sales_sync: SalesSyncJob
    time_record_sync: TimeRecordSyncJob
    table_order_sending: SendTableOrdersJob


@dataclass
class HttpWiring:
    """O que `create_app()` registra, montado sem que ele conheça features.

    Os registradores recebem o `app` porque só ele registra exception handlers. O mapa de
    overrides é um só: as chaves são as funções `_get_*` de cada router, já distintas entre
    módulos.
    """

    routers: tuple[APIRouter, ...]
    register_error_handlers: tuple[Callable[[FastAPI], None], ...]
    dependency_overrides: dict[Callable[..., Any], Callable[..., Any]]
    # Stage 13.4: roda antes de toda rota dos routers acima; `None` desligado.
    write_gate: WriteGate | None


def wire_dependencies(
    settings: Settings | None = None,
    *,
    email_sender: EmailSender | None = None,
    engine: Engine | None = None,
) -> ApplicationDependencies:
    """Monta o grafo de dependências completo e devolve o contêiner.

    Chamado uma única vez na inicialização da aplicação (dentro de `create_app()`). Um módulo vem
    depois dos que ele lê, e lê pela fachada do dono (ADR 0.0.0034).

    **Sem singleton global.** O `Engine` vive dentro dos repositórios que o receberam; não há
    variável de módulo guardando conexão, e duas chamadas devolvem dois grafos independentes.
    Montar o grafo não abre conexão: o boot não falha por um Postgres que ainda está subindo.

    **`email_sender` é uma costura, não um atalho de teste.** É o que permite ao e2e trocar **só**
    o envio de e-mail (ADR 0.0.0004 §Decision 7) sem alcançar atributo privado de use case nem
    montar um segundo grafo. `engine` serve a `wire_command_dependencies`, que monta mais um
    repositório sobre o mesmo.
    """
    cfg = settings or get_settings()
    common = wire_common(cfg, email_sender=email_sender, engine=engine)
    identity = wire_identity(common)
    shared = identity.facades
    # Staff pergunta à escala e ao ponto antes de apagar, e os dois leem staff: a fachada que
    # responde não depende dele, e por isso é montada antes (ADR 0.0.0043).
    staff = wire_staff(
        common,
        shared,
        schedule_usage=wire_scheduling_usage(common),
        clock_usage=wire_timeclock_usage(common),
    )
    scheduling = wire_scheduling(common, shared, staff=staff.read)
    pos = wire_pos(common, shared)
    catalog = wire_catalog(common, shared, pos_catalog=pos.products)
    inventory = wire_inventory(common, shared, catalog=catalog.read, pos_sales=pos.sales)
    billing = wire_billing(common, shared)
    ordering = wire_ordering(
        common,
        shared,
        catalog=catalog.read,
        pos_orders=pos.orders,
        write_access=billing.write_access,
    )
    timeclock = wire_timeclock(common, shared, staff_read=staff.read, schedule_read=scheduling.read)
    hub = wire_hub(
        shared, staff=staff.read, schedule=scheduling.read, attendance=timeclock.attendance
    )
    delivery = wire_delivery(common, shared, pos_deliveries=pos.delivery_orders)
    return ApplicationDependencies(
        identity=identity.container,
        staff=staff.container,
        scheduling=scheduling.container,
        pos=pos.container,
        catalog=catalog.container,
        inventory=inventory,
        billing=billing.container,
        ordering=ordering,
        timeclock=timeclock.container,
        hub=hub,
        delivery=delivery,
        database_health_check=DatabaseHealthCheck(cfg.database_url),
    )


def wire_command_dependencies(settings: Settings) -> CommandDependencies:
    """Monta os comandos sem usuário sobre o mesmo grafo da API.

    É o único lugar que recebe a `IdentitySystemActorFacade` (ADR 0.0.0037 §6): cada trabalho
    leva só a emissão da sua finalidade.
    """
    engine = build_engine(settings.database_url)
    deps = wire_dependencies(settings, email_sender=RefusingSender(), engine=engine)
    actors = wire_identity_command(engine)
    return CommandDependencies(
        sales_sync=wire_pos_command(
            deps.pos, lambda tenant_id: actors.issue("sales_sync", tenant_id=tenant_id)
        ),
        time_record_sync=wire_timeclock_command(
            deps.timeclock,
            lambda tenant_id: actors.issue("timeclock_sync", tenant_id=tenant_id),
            settings=settings,
        ),
        table_order_sending=wire_ordering_command(
            deps.ordering,
            lambda tenant_id: actors.issue("table_order_sending", tenant_id=tenant_id),
        ),
    )


def build_http_wiring(deps: ApplicationDependencies) -> HttpWiring:
    """Junta as rotas dos módulos no que `create_app()` registra.

    A ordem dos blocos é a do OpenAPI publicado, que o frontend guarda em
    `openapi.snapshot.json`: por isso três módulos vêm em mais de um bloco, e módulo novo entra no
    fim.
    """
    stock, invoices, depletion_and_replenishment = wire_inventory_http(deps.inventory)
    subscription, signup_and_payment = wire_billing_http(deps.billing)
    deliveries, pos_import = wire_delivery_http(deps.delivery)
    blocks = (
        wire_identity_http(deps.identity),
        wire_staff_http(deps.staff),
        wire_scheduling_http(deps.scheduling),
        wire_catalog_http(deps.catalog),
        stock,
        wire_pos_http(deps.pos),
        wire_ordering_http(deps.ordering),
        subscription,
        deliveries,
        invoices,
        signup_and_payment,
        wire_timeclock_http(deps.timeclock),
        depletion_and_replenishment,
        wire_hub_http(deps.hub),
        pos_import,
    )
    return HttpWiring(
        routers=tuple(router for block in blocks for router in block.routers),
        register_error_handlers=tuple(
            register for block in blocks for register in block.register_error_handlers
        ),
        dependency_overrides={
            provider: dependency
            for block in blocks
            for provider, dependency in block.dependency_overrides.items()
        },
        write_gate=deps.billing.write_gate,
    )
