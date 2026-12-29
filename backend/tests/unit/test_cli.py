"""O comando agendado: uma falha não impede as outras, o código de saída e o que se imprime.

Os comandos de verdade estão em `tests/integration/test_cli.py` e `test_cli_table_orders.py`.
"""

import logging
from collections.abc import Callable, Iterator
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import OperationalError

from restaurant_hub import cli
from restaurant_hub.composition_root import wire_command_dependencies
from restaurant_hub.features.ordering.adapters.inbound.cli.send_orders_job import (
    SendTableOrdersJob,
)
from restaurant_hub.features.pos.adapters.inbound.cli.sales_sync_job import SalesSyncJob
from restaurant_hub.features.timeclock.adapters.inbound.cli.time_record_sync_job import (
    ClockAddress,
    TimeRecordSyncJob,
)
from restaurant_hub.shared.application.errors import ApplicationError
from restaurant_hub.shared.infrastructure.config.settings import Settings

pytestmark = pytest.mark.unit

_SECRET = "senha-que-a-biblioteca-citou"


class _Refused(ApplicationError):
    pass


class _Job:
    def __init__(self, *parts: tuple[str, Callable[[], str]]) -> None:
        self._parts = parts

    def parts(self) -> Iterator[tuple[str, Callable[[], str]]]:
        yield from self._parts


def _raise(error: Exception) -> Callable[[], str]:
    def work() -> str:
        raise error

    return work


def test_a_falha_de_uma_parte_nao_impede_as_outras(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    job = _Job(
        ("u1", _raise(_Refused("chaves recusadas"))),
        ("u2", _raise(RuntimeError(_SECRET))),
        ("u3", lambda: "7 dias"),
    )

    with caplog.at_level(logging.DEBUG):
        assert cli.run(job) == 1

    assert capsys.readouterr().out.splitlines() == [
        "FALHA u1: _Refused: chaves recusadas",
        "FALHA u2: RuntimeError",
        "ok u3: 7 dias",
        "Resumo: 1 ok, 2 com falha.",
    ]
    # O erro que não é nosso deixa no log de onde veio, sem a mensagem dele.
    [record] = caplog.records
    assert "RuntimeError inesperado" in record.getMessage()
    assert "test_cli.py" in record.getMessage()
    assert _SECRET not in caplog.text


def test_nada_a_fazer_e_sucesso(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.run(_Job()) == 0
    assert capsys.readouterr().out == "Resumo: 0 ok, 0 com falha.\n"


@pytest.mark.parametrize(
    ("argument", "field"),
    [
        ("sync-sales", "sales_sync"),
        ("sync-timeclock", "time_record_sync"),
        ("send-table-orders", "table_order_sending"),
    ],
)
def test_cada_nome_roda_o_seu_trabalho(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argument: str,
    field: str,
) -> None:
    names = ("sales_sync", "time_record_sync", "table_order_sending")
    jobs = {name: _Job((name, lambda: "feito")) for name in names}
    monkeypatch.setattr(cli, "wire_command_dependencies", lambda _: SimpleNamespace(**jobs))

    assert cli.main([argument]) == 0
    assert capsys.readouterr().out.splitlines()[0] == f"ok {field}: feito"


def test_o_postgres_fora_do_ar_antes_de_comecar_e_exit_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class _Down:
        def parts(self) -> Iterator[tuple[str, Callable[[], str]]]:
            raise OperationalError("SELECT", {}, Exception(_SECRET))

    monkeypatch.setattr(
        cli, "wire_command_dependencies", lambda _: SimpleNamespace(sales_sync=_Down())
    )

    assert cli.main(["sync-sales"]) == cli.DID_NOT_RUN
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", "Falha no Postgres: nada foi sincronizado.\n")


@pytest.mark.parametrize("arguments", [[], ["sync"], ["sync-sales", "u1"]])
def test_argumento_errado_e_exit_2(arguments: list[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        cli.main(arguments)
    assert raised.value.code == cli.DID_NOT_RUN


def test_o_wiring_dos_comandos_partilha_o_engine_e_le_os_relogios_da_configuracao() -> None:
    settings = Settings.model_validate(
        {
            "app_env": "production",
            "timeclock_person_key": "k" * 32,
            "timeclock_sources": [
                {
                    "tenant_id": "t1",
                    "unit_id": "u1",
                    "source_id": "clock-1",
                    "name": "Entrada",
                    "email": "operador@exemplo.test",
                    "password": "senha",
                    "equipment_id": 7,
                }
            ],
        }
    )

    commands = wire_command_dependencies(settings)

    assert isinstance(commands.sales_sync, SalesSyncJob)
    assert isinstance(commands.time_record_sync, TimeRecordSyncJob)
    assert commands.time_record_sync._clocks == (ClockAddress("t1", "u1", "clock-1"),)
    sales, records = commands.sales_sync._sync_sales, commands.time_record_sync._sync_time_records
    assert sales._sales._engine is records._records._engine  # type: ignore[attr-defined]
    assert isinstance(commands.table_order_sending, SendTableOrdersJob)
    submissions = commands.table_order_sending._send_orders._submissions
    assert submissions is commands.table_order_sending._list_units._submissions
    assert submissions._engine is sales._sales._engine  # type: ignore[attr-defined]
