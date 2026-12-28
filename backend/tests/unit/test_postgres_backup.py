"""Recusas e linha de comando do `scripts/postgres_backup.py` (issue #329, ADR 0.0.0033).

Sem Docker nem banco: o `subprocess.run` é gravado. A prova de que o dump restaura
os dados está em `tests/integration/test_postgres_backup.py`.
"""

import subprocess
from pathlib import Path

import postgres_backup as script
import pytest
import yaml
from sqlalchemy import make_url

from tests._monorepo import BACKEND_ROOT

pytestmark = pytest.mark.unit

_PASSWORD = "s3nha-que-nao-pode-vazar"
_URL = make_url(f"postgresql+psycopg://ops:{_PASSWORD}@localhost:5444/restaurant_hub")
_REMOTE = make_url(f"postgresql+psycopg://ops:{_PASSWORD}@db.example.com/restaurant_hub")


class _Recorder:
    """Troca o `subprocess.run`: grava as chamadas e devolve o exit code pedido."""

    def __init__(self, exit_codes: dict[str, int] | None = None) -> None:
        self.exit_codes = exit_codes or {}
        self.calls: list[tuple[list[str], dict[str, str]]] = []

    def __call__(
        self, command: list[str], *, env: dict[str, str], **_: object
    ) -> subprocess.CompletedProcess[bytes]:
        self.calls.append((command, env))
        tool = next(part for part in command if part.endswith(("pg_dump", "pg_restore")))
        return subprocess.CompletedProcess(command, self.exit_codes.get(Path(tool).name, 0))


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> _Recorder:
    recorder = _Recorder()
    monkeypatch.setattr("subprocess.run", recorder)
    monkeypatch.setattr("shutil.which", lambda name: f"/bin/{name}")
    return recorder


@pytest.fixture
def dump(tmp_path: Path) -> Path:
    path = tmp_path / "x.dump"
    path.write_bytes(b"PGDMP")
    return path


@pytest.mark.parametrize("native", [False, True])
def test_a_senha_vai_pelo_ambiente_e_nunca_pela_linha_de_comando(
    recorder: _Recorder, tmp_path: Path, native: bool
) -> None:
    script.backup(_URL, tmp_path, native=native)

    assert [env["PGPASSWORD"] for _, env in recorder.calls] == [_PASSWORD, _PASSWORD]
    for command, _ in recorder.calls:
        assert _PASSWORD not in " ".join(command)


@pytest.mark.parametrize(
    ("platform", "host", "network"),
    [("linux", "localhost", ["--network", "host"]), ("win32", "host.docker.internal", [])],
)
def test_o_conteiner_alcanca_o_loopback_do_host(
    recorder: _Recorder,
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
    host: str,
    network: list[str],
) -> None:
    monkeypatch.setattr("sys.platform", platform)

    script.run_client(["pg_dump"], _URL, native=False)

    command, env = recorder.calls[0]
    assert (env["PGHOST"], env["PGPORT"], env["PGDATABASE"]) == (host, "5444", "restaurant_hub")
    assert command[4:-2][: len(network)] == network
    assert ("--network" in command) is bool(network)


def test_host_remoto_vai_como_esta(recorder: _Recorder, tmp_path: Path) -> None:
    script.backup(_REMOTE.update_query_dict({"sslmode": "require"}), tmp_path)

    command, env = recorder.calls[0]
    assert (env["PGHOST"], env["PGPORT"], env["PGSSLMODE"]) == ("db.example.com", "5432", "require")
    assert "PGSSLMODE" in command
    assert "--network" not in command


def test_parametro_da_url_que_o_script_nao_repassa_e_recusado(
    recorder: _Recorder, tmp_path: Path
) -> None:
    """Ignorar `sslrootcert` conectaria sem a verificação que a URL pediu."""
    url = _REMOTE.update_query_dict({"sslrootcert": "/ca.pem"})

    with pytest.raises(script.BackupError, match="sslrootcert"):
        script.backup(url, tmp_path)

    assert recorder.calls == []


def test_a_imagem_do_cliente_e_a_do_compose() -> None:
    """O `pg_dump` recusa servidor de versão maior que a dele."""
    compose = yaml.safe_load((BACKEND_ROOT / "docker-compose.yml").read_text(encoding="utf-8"))

    assert compose["services"]["postgres"]["image"] == script.CLIENT_IMAGE


@pytest.mark.parametrize("failing_tool", ["pg_dump", "pg_restore"])
def test_backup_que_falha_nao_deixa_arquivo(
    recorder: _Recorder, tmp_path: Path, failing_tool: str
) -> None:
    """Nem o dump que falhou, nem o que a releitura reprovou: um `.dump` é sempre completo."""
    recorder.exit_codes[failing_tool] = 1

    with pytest.raises(script.BackupError, match=failing_tool) as error:
        script.backup(_URL, tmp_path)

    assert list(tmp_path.iterdir()) == []
    assert _PASSWORD not in str(error.value)


def test_restore_no_banco_da_database_url_exige_confirmacao(
    recorder: _Recorder, dump: Path
) -> None:
    with pytest.raises(script.BackupError, match="--confirm-current-database"):
        script.restore(dump, "restaurant_hub", _URL)

    assert recorder.calls == []


def test_restore_confirmado_no_banco_da_database_url_chega_ao_pg_restore(
    recorder: _Recorder, monkeypatch: pytest.MonkeyPatch, dump: Path
) -> None:
    """O servidor novo e vazio de uma recuperação, já apontado pela `DATABASE_URL`."""
    monkeypatch.setattr(script, "_create_if_missing", lambda _: True)

    script.restore(dump, "restaurant_hub", _URL, confirm_current_database=True)

    command, _ = recorder.calls[-1]
    assert "--dbname=restaurant_hub" in command
    assert "--single-transaction" in command


@pytest.mark.parametrize("name", ["", "Maiuscula", 'x"; DROP DATABASE y', "a-b", "x" * 64])
def test_restore_recusa_nome_de_banco_que_precisaria_de_escape(
    recorder: _Recorder, dump: Path, name: str
) -> None:
    with pytest.raises(script.BackupError, match="nome do banco"):
        script.restore(dump, name, _URL)

    assert recorder.calls == []


def test_restore_de_arquivo_ausente_ou_corrompido_nao_chega_ao_banco(
    recorder: _Recorder, monkeypatch: pytest.MonkeyPatch, dump: Path, tmp_path: Path
) -> None:
    monkeypatch.setattr(script, "_create_if_missing", lambda _: pytest.fail("tocou no banco"))
    recorder.exit_codes["pg_restore"] = 1

    with pytest.raises(script.BackupError, match="não existe"):
        script.restore(tmp_path / "ausente.dump", "drill", _URL)
    with pytest.raises(script.BackupError, match="pg_restore falhou"):
        script.restore(dump, "drill", _URL)


@pytest.mark.parametrize(("flag", "tool"), [([], "docker"), (["--native"], "pg_dump")])
def test_cliente_ausente_vira_mensagem_e_exit_1(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    flag: list[str],
    tool: str,
) -> None:
    monkeypatch.setenv("DATABASE_URL", _URL.render_as_string(hide_password=False))
    monkeypatch.setattr("shutil.which", lambda _: None)

    assert script.main(["backup", "--output-dir", str(tmp_path), *flag]) == 1

    output = capsys.readouterr()
    assert f"`{tool}` não está no PATH" in output.err
    assert _PASSWORD not in output.err + output.out
