"""O comando que apaga o dado de cliente vencido: saída, exit code e o boot de produção.

A prova contra o banco está em `tests/integration/test_erase_delivery_customer_data.py`.
"""

from types import SimpleNamespace

import erase_delivery_customer_data as script
import pytest
from sqlalchemy.exc import OperationalError

from restaurant_hub.shared.application.ports.out.email_sender import EmailSender

pytestmark = pytest.mark.unit


def _wire(monkeypatch: pytest.MonkeyPatch, execute: object) -> list[EmailSender]:
    senders: list[EmailSender] = []

    def wire(_settings: object, *, email_sender: EmailSender) -> SimpleNamespace:
        senders.append(email_sender)
        return SimpleNamespace(
            delivery=SimpleNamespace(erase_customer_data=SimpleNamespace(execute=execute))
        )

    monkeypatch.setattr(script, "wire_dependencies", wire)
    return senders


def test_imprime_so_a_contagem_e_nao_envia_email(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (senders, code) = _wire(monkeypatch, lambda: 3), script.main()

    assert code == 0
    assert capsys.readouterr().out == "Dado de cliente apagado em 3 entrega(s).\n"
    with pytest.raises(RuntimeError, match="não envia e-mail"):
        senders[0].send(None)  # type: ignore[arg-type]


def test_banco_fora_do_ar_e_exit_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail() -> int:
        raise OperationalError("UPDATE deliveries", {}, Exception("connection refused"))

    _wire(monkeypatch, fail)

    assert script.main() == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", "Falha no Postgres: connection refused\n")
