"""Entrypoint dos comandos sem usuário, para o agendador da hospedagem (issue #400).

Uso (na imagem de produção ou, com `uv run`, em `backend/`):
    python -m restaurant_hub.cli sync-sales       # a venda do PDV, de todas as unidades ligadas
    python -m restaurant_hub.cli sync-timeclock   # as marcações de todos os relógios configurados
    python -m restaurant_hub.cli send-table-orders  # os pedidos das mesas, ao PDV (a cada minuto)

Imprime uma linha por unidade ou relógio e um resumo. A falha de um não impede os outros. O texto
nunca traz credencial, dado de pessoa nem valor de venda.

Repetir é seguro, também com dois comandos ao mesmo tempo. No `send-table-orders`, o PDV fora do ar
não é falha: o pedido espera, e a equipe o vê na lista do caixa (ADR 11.5.0001).

Exit codes:
  0  tudo sincronizado (ou nada ligado)
  1  ao menos uma unidade ou relógio falhou; as linhas `FALHA` dizem quais
  2  não rodou: argumento errado, ou o Postgres não respondeu antes da primeira unidade
"""

import argparse
import logging
import sys
import traceback
from collections.abc import Callable, Iterator, Sequence
from typing import Final, Protocol

from sqlalchemy.exc import OperationalError

from restaurant_hub.composition_root import CommandDependencies, wire_command_dependencies
from restaurant_hub.shared.application.errors import ApplicationError
from restaurant_hub.shared.domain.exceptions.base import DomainError
from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.logging.config import configure_logging

logger = logging.getLogger(__name__)

DONE: Final = 0
SOME_FAILED: Final = 1
DID_NOT_RUN: Final = 2


class Job(Protocol):
    """O trabalho de um comando, em partes independentes."""

    def parts(self) -> Iterator[tuple[str, Callable[[], str]]]:
        """O nome de cada parte e a chamada que a faz e devolve o que fez."""
        ...


_JOBS: Final[dict[str, Callable[[CommandDependencies], Job]]] = {
    "sync-sales": lambda commands: commands.sales_sync,
    "sync-timeclock": lambda commands: commands.time_record_sync,
    "send-table-orders": lambda commands: commands.table_order_sending,
}


def run(job: Job) -> int:
    """Faz todas as partes e devolve o código de saída."""
    done = failed = 0
    for name, work in job.parts():
        try:
            outcome = work()
        except Exception as error:
            failed += 1
            _log_unexpected(error)
            print(f"FALHA {name}: {_reason(error)}")
        else:
            done += 1
            print(f"ok {name}: {outcome}")
    print(f"Resumo: {done} ok, {failed} com falha.")
    return SOME_FAILED if failed else DONE


def _reason(error: Exception) -> str:
    """A mensagem dos erros nossos, escrita para ser lida; dos outros, só o tipo.

    A mensagem de uma biblioteca pode citar o valor que recebeu.
    """
    kind = type(error).__name__
    return f"{kind}: {error}" if isinstance(error, ApplicationError | DomainError) else kind


def _log_unexpected(error: Exception) -> None:
    """De onde veio o erro que não é nosso, também sem a mensagem dele."""
    if not isinstance(error, ApplicationError | DomainError):
        frames = "".join(traceback.format_tb(error.__traceback__))
        logger.error("%s inesperado:\n%s", type(error).__name__, frames)


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada da linha de comando."""
    parser = argparse.ArgumentParser(prog="restaurant_hub.cli")
    parser.add_argument("job", choices=sorted(_JOBS))
    chosen = parser.parse_args(argv).job
    settings = Settings()
    configure_logging(settings.log_level)
    try:
        return run(_JOBS[chosen](wire_command_dependencies(settings)))
    except OperationalError:
        print("Falha no Postgres: nada foi sincronizado.", file=sys.stderr)
        return DID_NOT_RUN


if __name__ == "__main__":
    sys.exit(main())
