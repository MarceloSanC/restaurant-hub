"""Dois workers do pytest-xdist rodam em bancos distintos — issue #168.

A prova é uma corrida de verdade: um pytest filho com `-n 2 --dist each` roda uma
sonda em cada worker, e cada sonda anota o `current_database()` que a fixture
`database_url` lhe entregou. A sonda pede só o `database_url` (não o `engine`):
o que se mede é o banco do worker, não a migration.

O banco base do filho é o `database_url` desta sessão. Sob o próprio `-n`, o
desta sessão já é `<banco>_xdist_gwN`, e os bancos do filho derivam dele
(`<banco>_xdist_gwN_xdist_gw0`): o filho nunca recicla o banco de um worker vivo
da corrida que o disparou.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import Engine, make_url, text

from tests.conftest import MUTMUT_MUTANT_ENV

pytestmark = [pytest.mark.integration]

_BACKEND = Path(__file__).resolve().parents[2]
_WORKERS = ("gw0", "gw1")

_PROBE = """
import os
from pathlib import Path

from sqlalchemy import create_engine, text


def test_anota_o_banco_do_worker(database_url: str) -> None:
    engine = create_engine(database_url)
    try:
        with engine.connect() as connection:
            name = connection.execute(text("SELECT current_database()")).scalar()
    finally:
        engine.dispose()
    Path(os.environ["PROBE_OUT"], os.environ["PYTEST_XDIST_WORKER"]).write_text(str(name))
"""


def _exists(engine: Engine, name: str) -> bool:
    with engine.connect() as connection:
        found = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}
        ).scalar()
    return found is not None


def test_dois_workers_do_xdist_rodam_em_bancos_distintos(
    engine: Engine, database_url: str, tmp_path: Path
) -> None:
    probe_dir = tmp_path / "probe"
    probe_dir.mkdir()
    (probe_dir / "test_probe.py").write_text(_PROBE, encoding="utf-8")
    # Ini vazio: a corrida filha não herda o `testpaths` nem os markers do pyproject.
    (probe_dir / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()

    env = {
        key: value
        for key, value in os.environ.items()
        # Sob o `-n` da corrida mãe, o `PYTEST_XDIST_WORKER` dela não pode vazar.
        if key != MUTMUT_MUTANT_ENV and not key.startswith("PYTEST_XDIST_")
    }
    env |= {
        "DATABASE_URL": database_url,
        "PROBE_OUT": str(out),
        # `tests.conftest` se importa da raiz do backend e `database_url_guard` de `scripts/`
        # (o `pythonpath` do pyproject não vale aqui: a corrida filha usa um ini vazio).
        "PYTHONPATH": os.pathsep.join([str(_BACKEND), str(_BACKEND / "scripts")]),
    }
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "tests.conftest",
            "-p",
            "no:cacheprovider",
            "-c",
            str(probe_dir / "pytest.ini"),
            "-n",
            str(len(_WORKERS)),
            "--dist",
            "each",
            "-q",
            str(probe_dir / "test_probe.py"),
        ],
        cwd=_BACKEND,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr

    base = make_url(database_url).database
    seen = {path.name: path.read_text(encoding="utf-8") for path in out.iterdir()}
    assert seen == {worker: f"{base}_xdist_{worker}" for worker in _WORKERS}
    assert len(set(seen.values())) == len(_WORKERS)
    # Cada worker dropou o seu banco no fim da sessão.
    for name in seen.values():
        assert not _exists(engine, name)
