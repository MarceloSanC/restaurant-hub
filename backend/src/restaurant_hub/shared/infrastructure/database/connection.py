"""Fábrica de Engine SQLAlchemy.

`build_engine()` cria o pool de conexões configurado para produção: pool_pre_ping
detecta conexões mortas antes de usá-las; pool_size e max_overflow controlam
a concorrência. Em testes de integração, substitua database_url por SQLite
in-memory para isolar o banco sem precisar de PostgreSQL rodando.
"""

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from restaurant_hub.shared.infrastructure.config.settings import get_settings


def build_engine(database_url: str | None = None) -> Engine:
    """Cria e retorna um Engine SQLAlchemy configurado.

    Args:
        database_url: URL de conexão. Se None, usa settings.database_url.
                      Passe explicitamente em testes para usar SQLite.

    Returns:
        Engine com pool de conexões pronto para uso.
    """
    url = database_url or get_settings().database_url

    # pool_pre_ping=True: verifica a conexão antes de entregá-la ao código
    # pool_size=5: conexões mantidas abertas no pool (ajuste para produção)
    # max_overflow=10: conexões extras além do pool_size em picos de carga
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        # Sessão em UTC (Stage 2.3). O psycopg devolve `timestamptz` no fuso da
        # SESSÃO, não em UTC: sem fixar, o mesmo instante volta como -03:00 numa
        # máquina em America/Sao_Paulo e +00:00 no runner, e o `is_active` de uma
        # sessão passa a depender do fuso de quem consulta.
        #
        # O mapper também normaliza com `.astimezone(UTC)` — cinto e suspensório
        # deliberados: esta fixação cobre o caminho de produção, e a do mapper cobre
        # qualquer `Engine` construído fora daqui (um script, um teste, a 2.4).
        connect_args={"options": "-c timezone=UTC"},
        # Sem isto, o erro de qualquer instrução traz os valores dela na mensagem, e um
        # traceback leva nome e endereço de cliente para o log (Stage 12.2, ADR 12.1.0002).
        hide_parameters=True,
    )
