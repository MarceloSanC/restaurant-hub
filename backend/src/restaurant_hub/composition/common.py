"""O que a montagem de todo bounded context recebe, montado uma vez (ADR 0.0.0042).

Os arquivos vizinhos só importam este: um módulo não importa a montagem de outro, e o que lê do
outro chega por parâmetro, como fachada do dono (ADR 0.0.0034).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, FastAPI, Request
from sqlalchemy import Engine

from restaurant_hub.features.identity.application.facade import (
    AccessPrincipal,
    IdentityAccessFacade,
    IdentityAccountNameFacade,
    IdentityAudienceFacade,
    IdentityFacade,
    IdentityModuleFacade,
    IdentityRestaurantFacade,
    IdentitySignupFacade,
    IdentityUnitFacade,
    IdentityVisibleUnitsFacade,
)
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.email_sender import EmailSender
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator
from restaurant_hub.shared.infrastructure.clock.system_clock import SystemClock
from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.database.connection import build_engine
from restaurant_hub.shared.infrastructure.email.console_sender import ConsoleSender
from restaurant_hub.shared.infrastructure.uuid_generator.uuid4_generator import Uuid4Generator


@dataclass(frozen=True)
class Common:
    """Configuração e infraestrutura que os módulos dividem.

    Um `Engine` só: a unidade de trabalho de identity é chaveada por ele, e um repositório de
    outro engine escreveria fora dela em silêncio (ADR 2.6.0001).
    """

    settings: Settings
    engine: Engine
    clock: Clock
    id_generator: IdGenerator
    email_sender: EmailSender


@dataclass(frozen=True)
class IdentityFacades:
    """O que todo módulo pode ler de identity, uma fachada por assunto.

    O `AccessGuard` de cada módulo recebe `access`, para autorizar, e `authenticate_request`, o
    `IdentityGuard` das rotas de identity: uma decisão de acesso para todos, sobre o mesmo grafo
    (ADR 0.0.0016). A emissão do ator de sistema não está aqui: quem a recebe é só o comando
    (`wire_identity_command`, ADR 0.0.0037 §6).
    """

    access: IdentityAccessFacade
    authenticate_request: Callable[[object], AccessPrincipal]
    # 401 se a conta do token não vale mais; quem pergunta é a porta da escrita, de billing.
    confirm_account: Callable[[Request], None]
    accounts: IdentityFacade
    account_names: IdentityAccountNameFacade
    audience: IdentityAudienceFacade
    modules: IdentityModuleFacade
    restaurants: IdentityRestaurantFacade
    signup: IdentitySignupFacade
    units: IdentityUnitFacade
    visible_units: IdentityVisibleUnitsFacade


@dataclass(frozen=True)
class ModuleHttp:
    """Um bloco de rotas de um módulo: o que `build_http_wiring` junta aos dos outros.

    As chaves de `dependency_overrides` são os provedores `_get_*` de cada router, ligados um a um
    e não por convenção de nome: o teste de cada módulo cobra que nenhum fique sem ligação.
    """

    routers: tuple[APIRouter, ...]
    dependency_overrides: dict[Callable[..., Any], Callable[..., Any]]
    # Só o primeiro bloco do módulo os registra.
    register_error_handlers: tuple[Callable[[FastAPI], None], ...] = ()


def wire_common(
    settings: Settings, *, email_sender: EmailSender | None, engine: Engine | None
) -> Common:
    """Monta a infraestrutura comum. Não abre conexão: o pool do `Engine` é preguiçoso.

    O `ConsoleSender` escreve local, nada sai da máquina (ADR 0.0.0004 §Decision 7). O provedor
    real é a troca de uma linha aqui. Fora de desenvolvimento e teste, sem sender injetado, o boot
    falha (issue #171).
    """
    return Common(
        settings=settings,
        engine=engine or build_engine(settings.database_url),
        clock=SystemClock(),
        id_generator=Uuid4Generator(),
        email_sender=(
            email_sender
            if email_sender is not None
            else ConsoleSender.for_environment(settings.app_env)
        ),
    )
