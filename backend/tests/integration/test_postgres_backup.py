"""O dump restaura os dados num banco novo (issue #329, critério 3 do ADR 0.0.0033).

Roda o `scripts/postgres_backup.py` de verdade, com o `pg_dump` e o `pg_restore` do
contêiner. A restauração vai sempre para um banco descartável, criado pelo próprio
script e dropado no fim; o banco da suíte só é lido. Exige o Docker, como o Postgres
do gate, e não se pula sem ele (ADR 2.3.0001).
"""

import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import postgres_backup as script
import pytest
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.pool import NullPool

from tests.conftest import TABELAS_EM_ORDEM_DE_LIMPEZA

pytestmark = pytest.mark.integration


@pytest.fixture
def source(banco_limpo: Engine, database_url: str, monkeypatch: pytest.MonkeyPatch) -> Engine:
    """O banco da suíte, com dados, apontado pela `DATABASE_URL` que o script lê."""
    monkeypatch.setenv("DATABASE_URL", database_url)
    with banco_limpo.begin() as connection:
        connection.execute(
            text("INSERT INTO restaurants (id, name) VALUES ('r1', 'Açaí & Cia'), ('r2', '''x''')")
        )
        connection.execute(
            text(
                "INSERT INTO units (id, restaurant_id, name, timezone) VALUES "
                "('u1', 'r1', 'Centro', 'America/Sao_Paulo'), ('u2', 'r2', 'Norte', 'UTC')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO users (id, email, role, tenant_id, password_hash) VALUES "
                "('a1', 'dona@x.com', 'owner', 'r1', '$argon2id$v=19$abc')"
            )
        )
    return banco_limpo


@pytest.fixture
def disposable(database_url: str) -> Iterator[str]:
    """Nome de um banco que ainda não existe; o que o script criar é dropado aqui."""
    name = f"restore_test_{uuid.uuid4().hex}"
    yield name
    admin = create_engine(database_url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


def _contents(engine: Engine) -> dict[str, Any]:
    """As linhas de todas as tabelas, a revisão do schema e as constraints."""
    with engine.connect() as connection:
        contents: dict[str, Any] = {
            table: sorted(map(repr, connection.execute(text(f"SELECT * FROM {table}"))))
            for table in (*TABELAS_EM_ORDEM_DE_LIMPEZA, "alembic_version")
        }
        contents["constraints"] = sorted(
            map(
                repr,
                connection.execute(
                    text(
                        "SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid) "
                        "FROM pg_constraint WHERE connamespace = 'public'::regnamespace"
                    )
                ),
            )
        )
        contents["indexes"] = sorted(
            map(
                repr,
                connection.execute(
                    text("SELECT indexdef FROM pg_indexes WHERE schemaname = 'public'")
                ),
            )
        )
    return contents


def _engine_for(database_url: str, database: str) -> Engine:
    return create_engine(
        make_url(database_url).set(database=database),
        poolclass=NullPool,
        connect_args={"options": "-c timezone=UTC"},
    )


def test_backup_restaura_os_mesmos_dados_num_banco_novo(
    source: Engine,
    database_url: str,
    disposable: str,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    before = _contents(source)

    assert script.main(["backup", "--output-dir", str(tmp_path)]) == 0, capfd.readouterr().err
    (dump,) = tmp_path.iterdir()
    assert dump.suffix == ".dump"
    assert script.main(["restore", str(dump), "--database", disposable]) == 0, (
        capfd.readouterr().err
    )

    assert _contents(_engine_for(database_url, disposable)) == before
    assert before["restaurants"], "a comparação não pode ser entre dois bancos vazios"

    # Restaurar de novo no mesmo nome é recusado: o banco já tem dados.
    capfd.readouterr()
    assert script.main(["restore", str(dump), "--database", disposable]) == 1
    assert "não está vazio" in capfd.readouterr().err

    # Nem a confirmação libera o banco da DATABASE_URL enquanto ele tiver dados.
    current = str(make_url(database_url).database)
    command = ["restore", str(dump), "--database", current]
    assert script.main(command) == 1
    assert "--confirm-current-database" in capfd.readouterr().err
    assert script.main([*command, "--confirm-current-database"]) == 1
    assert "não está vazio" in capfd.readouterr().err
    assert _contents(source) == before


def test_dump_truncado_e_recusado_antes_de_criar_o_banco(
    source: Engine, disposable: str, tmp_path: Path
) -> None:
    assert script.main(["backup", "--output-dir", str(tmp_path)]) == 0
    (dump,) = tmp_path.iterdir()
    dump.write_bytes(dump.read_bytes()[:-200])

    assert script.main(["restore", str(dump), "--database", disposable]) == 1

    with source.connect() as connection:
        created = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": disposable}
        ).first()
    assert created is None


def test_servidor_inacessivel_vira_exit_1_sem_a_senha(
    database_url: str,
    disposable: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    """Senha errada, com o cliente real: nem ele nem o script a repetem."""
    url = make_url(database_url).set(password="senha-errada-e-secreta")
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    dump = tmp_path / "x.dump"
    dump.write_bytes(b"")
    monkeypatch.setattr(script, "check_archive", lambda *_args, **_kwargs: None)

    assert script.main(["backup", "--output-dir", str(tmp_path / "out")]) == 1
    assert script.main(["restore", str(dump), "--database", disposable]) == 1

    output = capfd.readouterr()
    assert "senha-errada-e-secreta" not in output.out + output.err
    assert "Falha no Postgres" in output.err
    assert list((tmp_path / "out").iterdir()) == []
