"""Backup e restauração do Postgres (issue #329, ADR 0.0.0033).

Uso (de `backend/`; o servidor é o da `DATABASE_URL`, do ambiente ou do `.env`):
    uv run python scripts/postgres_backup.py backup [--output-dir backups]
    uv run python scripts/postgres_backup.py restore <arquivo.dump> --database <nome>

O `pg_dump` e o `pg_restore` rodam num contêiner da mesma imagem do compose: a
versão deles tem de acompanhar a do servidor, e a máquina que opera não precisa
tê-los. Com `--native`, o script usa os do `PATH`.

Nenhum caminho daqui apaga dado:
- o `restore` só escreve num banco vazio (cria o que não existe) e recusa o resto;
- se o banco pedido é o da própria `DATABASE_URL`, exige `--confirm-current-database`.

A senha vai aos clientes pela variável `PGPASSWORD`, nunca pela linha de comando,
que a lista de processos mostra; as mensagens daqui não imprimem a URL.

Exit codes:
  0  feito
  1  recusado ou falhou; o backup incompleto é removido
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import IO

from database_url_guard import is_loopback
from sqlalchemy import URL, Connection, create_engine, make_url, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from restaurant_hub.shared.infrastructure.config.settings import Settings

# A imagem do serviço `postgres` do compose; o teste cobra que as duas coincidam.
CLIENT_IMAGE = "postgres:16-alpine"

# Parâmetros da URL que a libpq também lê do ambiente. Os demais são recusados: um
# `sslmode` ou `sslrootcert` ignorado baixaria a segurança da conexão em silêncio.
QUERY_VARIABLES = {
    "sslmode": "PGSSLMODE",
    "channel_binding": "PGCHANNELBINDING",
    "connect_timeout": "PGCONNECT_TIMEOUT",
    "options": "PGOPTIONS",
}

# Vira argumento do `pg_restore` e identificador no `CREATE DATABASE`.
DATABASE_NAME = re.compile(r"[a-z_][a-z0-9_]{0,62}")

# Banco de manutenção, presente em todo cluster: o alvo pode ainda não existir.
MAINTENANCE_DATABASE = "postgres"


class BackupError(Exception):
    """Recusa ou falha com mensagem para quem opera, sem credencial."""


def describe(url: URL) -> str:
    """O alvo, sem usuário nem senha."""
    return f"{url.host}:{url.port or 5432}/{url.database}"


def connection_variables(url: URL, *, host: str) -> dict[str, str]:
    """A conexão de `url` nas variáveis de ambiente da libpq."""
    if not url.host or not url.database:
        raise BackupError("A DATABASE_URL precisa ter host e banco.")
    unsupported = sorted(set(url.query) - set(QUERY_VARIABLES))
    if unsupported:
        raise BackupError(f"Parâmetros da DATABASE_URL sem suporte aqui: {', '.join(unsupported)}.")
    variables = {"PGHOST": host, "PGPORT": str(url.port or 5432), "PGDATABASE": url.database}
    if url.username:
        variables["PGUSER"] = url.username
    if url.password:
        variables["PGPASSWORD"] = str(url.password)
    for name, value in url.query.items():
        variables[QUERY_VARIABLES[name]] = value if isinstance(value, str) else value[-1]
    return variables


def _require_executable(name: str, hint: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise BackupError(f"`{name}` não está no PATH. {hint}")
    return path


def run_client(
    client: list[str],
    url: URL,
    *,
    native: bool,
    stdin: IO[bytes] | None = None,
    stdout: IO[bytes] | int | None = None,
) -> None:
    """Roda `client` (`pg_dump` ou `pg_restore`, com argumentos) e falha se ele falhar.

    Do contêiner, o loopback do host é outro: no Linux ele entra na rede do host (o
    que alcança também a porta publicada só em 127.0.0.1); no Docker Desktop, o host
    atende por `host.docker.internal`.
    """
    tool, *arguments = client
    host = str(url.host)
    if native:
        variables = connection_variables(url, host=host)
        command = [_require_executable(tool, "Instale o cliente ou tire o --native."), *arguments]
    else:
        docker = _require_executable("docker", "Instale o Docker ou use --native.")
        network: list[str] = []
        if is_loopback(url.host):
            if sys.platform == "linux":
                network = ["--network", "host"]
            else:
                host = "host.docker.internal"
        variables = connection_variables(url, host=host)
        # `-e NOME`, sem valor: o docker copia o valor do ambiente deste processo.
        forwarded = [part for name in variables for part in ("-e", name)]
        command = [docker, "run", "--rm", "-i", *network, *forwarded]
        command += [CLIENT_IMAGE, tool, *arguments]
    completed = subprocess.run(
        command,
        env={**os.environ, **variables},
        stdin=subprocess.DEVNULL if stdin is None else stdin,
        stdout=stdout,
        check=False,
    )
    if completed.returncode != 0:
        raise BackupError(f"{tool} falhou em {describe(url)} (exit {completed.returncode}).")


def check_archive(dump: Path, url: URL, *, native: bool) -> None:
    """Lê o arquivo inteiro, sem tocar em banco: um dump truncado falha aqui.

    Sem `--dbname`, o `pg_restore` não conecta: só converte o arquivo em SQL.
    """
    with dump.open("rb") as source:
        run_client(
            ["pg_restore", "--file=-"],
            url,
            native=native,
            stdin=source,
            stdout=subprocess.DEVNULL,
        )


def backup(url: URL, output_dir: Path, *, native: bool = False) -> Path:
    """Grava `<banco>-<instante UTC>.dump` em `output_dir` e devolve o caminho.

    O arquivo só ganha o nome final depois de lido por inteiro: um `.dump` na pasta
    é sempre um backup completo. Nasce legível só pelo dono (em POSIX), porque leva
    dado pessoal e hash de senha.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    final = output_dir / f"{url.database}-{stamp}.dump"
    partial = final.with_name(f"{final.name}.partial")
    if final.exists():
        raise BackupError(f"{final} já existe.")
    descriptor = os.open(
        partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600
    )
    try:
        with os.fdopen(descriptor, "wb") as target:
            run_client(
                ["pg_dump", "--format=custom", "--no-owner", "--no-privileges"],
                url,
                native=native,
                stdout=target,
            )
        check_archive(partial, url, native=native)
        partial.rename(final)
    finally:
        partial.unlink(missing_ok=True)
    return final


@contextmanager
def _connect(url: URL) -> Iterator[Connection]:
    engine = create_engine(
        url,
        poolclass=NullPool,
        isolation_level="AUTOCOMMIT",
        connect_args={"connect_timeout": 10},
    )
    with engine.connect() as connection:
        yield connection


def _create_if_missing(url: URL) -> bool:
    """Cria o banco de `url` se ele não existe; devolve se criou."""
    with _connect(url.set(database=MAINTENANCE_DATABASE)) as connection:
        exists = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        ).first()
        if exists is None:
            connection.execute(text(f'CREATE DATABASE "{url.database}" TEMPLATE template0'))
    return exists is None


def _count_relations(connection: Connection) -> int:
    """Tabelas, visões e sequências do banco, fora as do sistema e as de extensões."""
    return int(
        connection.execute(
            text(
                "SELECT count(*) FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE c.relkind IN ('r', 'p', 'v', 'm', 'S', 'f') "
                "AND n.nspname <> 'information_schema' AND n.nspname !~ '^pg_' "
                "AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass "
                "AND d.objid = c.oid AND d.deptype = 'e')"
            )
        ).scalar_one()
    )


def restore(
    dump: Path,
    database: str,
    url: URL,
    *,
    confirm_current_database: bool = False,
    native: bool = False,
) -> None:
    """Restaura `dump` no banco `database`, vazio, do servidor de `url`.

    Numa transação só: se falhar no meio, o banco continua vazio e o comando pode
    ser repetido.
    """
    if DATABASE_NAME.fullmatch(database) is None:
        raise BackupError("O nome do banco aceita só minúsculas, dígitos e `_` (até 63).")
    if database == url.database and not confirm_current_database:
        raise BackupError(
            f"{describe(url)} é o banco da própria DATABASE_URL. Restaure em outro nome e "
            "depois aponte a aplicação para ele, ou repita com --confirm-current-database."
        )
    if not dump.is_file():
        raise BackupError(f"{dump} não existe.")
    check_archive(dump, url, native=native)

    target = url.set(database=database)
    if not _create_if_missing(target):
        with _connect(target) as connection:
            relations = _count_relations(connection)
        if relations:
            raise BackupError(
                f"{describe(target)} não está vazio ({relations} objetos). O restore só escreve "
                "em banco vazio: escolha outro nome."
            )
    with dump.open("rb") as source:
        run_client(
            [
                "pg_restore",
                f"--dbname={database}",
                "--no-owner",
                "--no-privileges",
                "--exit-on-error",
                "--single-transaction",
            ],
            target,
            native=native,
            stdin=source,
        )


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada da linha de comando."""
    parser = argparse.ArgumentParser(description="Backup e restauração do Postgres.")
    commands = parser.add_subparsers(dest="command", required=True)

    backup_parser = commands.add_parser("backup", help="grava um dump do banco da DATABASE_URL")
    backup_parser.add_argument("--output-dir", type=Path, default=Path("backups"))

    restore_parser = commands.add_parser("restore", help="restaura um dump num banco vazio")
    restore_parser.add_argument("dump", type=Path)
    restore_parser.add_argument("--database", required=True, help="banco de destino")
    restore_parser.add_argument(
        "--confirm-current-database",
        action="store_true",
        help="permite que o destino seja o banco da DATABASE_URL (ainda assim, só se vazio)",
    )
    for subparser in (backup_parser, restore_parser):
        subparser.add_argument(
            "--native",
            action="store_true",
            help="usa pg_dump/pg_restore do PATH em vez do contêiner",
        )
    args = parser.parse_args(argv)

    url = make_url(Settings().database_url)
    try:
        if args.command == "backup":
            path = backup(url, args.output_dir, native=args.native)
            print(f"Backup de {describe(url)} em {path} ({path.stat().st_size} bytes).")
        else:
            restore(
                args.dump,
                args.database,
                url,
                confirm_current_database=args.confirm_current_database,
                native=args.native,
            )
            print(f"{args.dump} restaurado em {describe(url.set(database=args.database))}.")
    except BackupError as exc:
        print(exc, file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"Falha no Postgres: {getattr(exc, 'orig', None) or exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
