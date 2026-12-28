"""Sonda de saúde do banco, usada pelo `GET /health` (issue #329, ADR 0.0.0033)."""

import logging

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

logger = logging.getLogger(__name__)

# O mínimo que o psycopg respeita (1 vale 2, como na libpq).
_CONNECT_TIMEOUT_SECONDS = 2
_STATEMENT_TIMEOUT_MS = 2000


class DatabaseHealthCheck:
    """Diz se o Postgres aceita uma conexão nova e responde a uma consulta.

    O `Engine` é próprio, sem pool: o da aplicação não tem `connect_timeout`, e uma
    conexão já aberta contra um host que sumiu da rede ficaria esperando o TCP
    desistir. Uma conexão nova a cada sonda falha dentro do `connect_timeout`.
    """

    def __init__(self, database_url: str) -> None:
        self._engine = create_engine(
            database_url,
            poolclass=NullPool,
            connect_args={
                "connect_timeout": _CONNECT_TIMEOUT_SECONDS,
                "options": f"-c statement_timeout={_STATEMENT_TIMEOUT_MS}",
            },
        )

    def is_reachable(self) -> bool:
        """A causa da falha vai para o log do servidor; quem chama só recebe `False`."""
        try:
            with self._engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            logger.warning("healthcheck: banco inacessível: %s", getattr(exc, "orig", None) or exc)
            return False
        return True
