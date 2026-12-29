"""Apaga o dado de cliente das entregas que passaram do prazo de guarda (ADR 12.1.0002).

Uso (de `backend/`; o servidor é o da `DATABASE_URL`, do ambiente ou do `.env`):
    uv run python scripts/erase_delivery_customer_data.py

Vale para todos os restaurantes. O prazo é o do domínio, não um argumento: encurtá-lo na linha de
comando apagaria dado em uso. A entrega continua, sem nome, telefone, endereço e observação.

Repetir é seguro, e depois de restaurar um backup é obrigatório: o que já havia sido apagado
volta com ele. Só a contagem é impressa.

Exit codes:
  0  feito
  1  o Postgres não respondeu; nada foi apagado
"""

from __future__ import annotations

import sys
from typing import Never

from sqlalchemy.exc import OperationalError

from restaurant_hub.composition_root import wire_dependencies
from restaurant_hub.shared.application.ports.out.email_sender import EmailMessage
from restaurant_hub.shared.infrastructure.config.settings import Settings


class _NoEmail:
    """O grafo pede um `EmailSender`, e em produção o de console se recusa a nascer (#171)."""

    def send(self, message: EmailMessage) -> Never:
        """Este comando não envia e-mail."""
        raise RuntimeError("este comando não envia e-mail")


def main() -> int:
    """Ponto de entrada da linha de comando."""
    dependencies = wire_dependencies(Settings(), email_sender=_NoEmail())
    try:
        erased = dependencies.delivery_erase_customer_data.execute()
    except OperationalError as exc:
        print(f"Falha no Postgres: {exc.orig}", file=sys.stderr)
        return 1
    print(f"Dado de cliente apagado em {erased} entrega(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
