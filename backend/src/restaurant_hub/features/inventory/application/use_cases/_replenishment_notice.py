"""O e-mail de reposição, enviado depois de cada gravação no livro (Stage 9.7, ADR 9.7.0001).

Módulo privado, fora da varredura de use cases: não há ator, e quem o chama é o livro, pelo
`OnRecorded` do port (L-SE7), depois do commit. Por isso ele vale para todo tipo de lançamento, e
nenhum use case precisa se lembrar de avisar.

- **Cruzamento** é o saldo passar de acima do ponto para o ponto ou abaixo dele na mesma gravação.
  Sai do próprio lançamento, que carrega a variação e o saldo: não há "já avisei" guardado, e o
  aviso volta a valer sozinho quando o saldo passa do ponto outra vez.
- **Destinatário** é a conta que ligou o aviso na unidade e ainda alcança o estoque dela.
- **Uma mensagem por gravação**: a nota ou o dia de venda que cruza dez pontos é um e-mail só.
- **Nunca levanta**: o lançamento já está gravado, e uma falha aqui viraria um 500 que convida a
  lançar de novo. A falha vai ao log, sem endereço nem mensagem da exceção.
"""

import logging
from collections.abc import Mapping
from decimal import Decimal
from typing import Final

from restaurant_hub.features.inventory.application.ports.out.alert_audience_directory import (
    AlertAudienceDirectory,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.reorder_point_repository import (
    ReorderPointRepository,
)
from restaurant_hub.features.inventory.application.ports.out.stock_alert_repository import (
    StockAlertRepository,
)
from restaurant_hub.features.inventory.domain.entities.reorder_point import ReorderPoint
from restaurant_hub.features.inventory.domain.entities.stock_entry import StockEntry
from restaurant_hub.features.inventory.domain.services.balance_change import (
    BalanceChange,
    balance_changes,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure
from restaurant_hub.shared.application.ports.out.email_sender import (
    EmailMessage,
    EmailSender,
)

_log = logging.getLogger(__name__)

# Total sobre `Measure`, com teste.
MEASURE_LABELS: Final[Mapping[Measure, str]] = {
    Measure.KILOGRAM: "kg",
    Measure.GRAM: "g",
    Measure.LITER: "l",
    Measure.MILLILITER: "ml",
    Measure.PIECE: "peça(s)",
}


class ReplenishmentNotifier:
    """Avisa quem pediu quando uma gravação leva insumos ao ponto de reposição."""

    def __init__(
        self,
        points: ReorderPointRepository,
        alerts: StockAlertRepository,
        ingredients: IngredientRepository,
        audience: AlertAudienceDirectory,
        email_sender: EmailSender,
    ) -> None:
        self._points = points
        self._alerts = alerts
        self._ingredients = ingredients
        self._audience = audience
        self._email_sender = email_sender

    def entries_recorded(self, entries: tuple[StockEntry, ...]) -> None:
        """O `OnRecorded` do livro. **Nunca levanta.**"""
        try:
            notices = self._notices(entries)
        except Exception as exc:  # o lançamento já foi gravado; só registra
            _log.error("aviso de reposição não montado (falha absorvida): erro=%s", _failure(exc))
            return
        for user_id, message in notices:
            try:
                self._email_sender.send(message)
            except Exception as exc:  # idem; os demais envios seguem
                _log.error(
                    "aviso de reposição não enviado (falha absorvida): user_id=%s erro=%s",
                    user_id,
                    _failure(exc),
                )

    def _notices(self, entries: tuple[StockEntry, ...]) -> tuple[tuple[str, EmailMessage], ...]:
        """Uma mensagem por destinatário; cada leitura só acontece se a anterior achou algo."""
        falls = [change for change in balance_changes(entries) if change.after < change.before]
        if not falls:
            return ()
        # Uma gravação é de uma unidade só (L-SE7).
        tenant_id, unit_id = falls[0].address.tenant_id, falls[0].address.unit_id
        points = {p.address: p for p in self._points.list_by_unit(tenant_id, unit_id)}
        crossed = {
            change.address.ingredient_id: (points[change.address], change)
            for change in falls
            if change.address in points
            and points[change.address].crossed(change.before, change.after)
        }
        if not crossed:
            return ()
        subscribers = self._alerts.list_subscribers(tenant_id, unit_id)
        if not subscribers:
            return ()
        audience = self._audience.audience_of(tenant_id, unit_id, subscribers)
        if audience is None:
            return ()
        lines = [
            _line(ingredient.name, *crossed[ingredient.id])
            for ingredient in self._ingredients.list_all(tenant_id)
            if ingredient.id in crossed
        ]
        return tuple(
            (user_id, _message(to, audience.unit_name, lines))
            for user_id, to in sorted(audience.emails.items())
        )


def _line(name: str, point: ReorderPoint, change: BalanceChange) -> str:
    measure = point.quantity.measure
    return (
        f"- {_one_line(name)}: saldo {_amount(change.after, measure)}, "
        f"ponto de reposição {_amount(point.quantity.amount, measure)}"
    )


def _message(to: str, unit_name: str, lines: list[str]) -> EmailMessage:
    unit = _one_line(unit_name)
    body = [
        f"Na unidade {unit}, chegou ao ponto de reposição:",
        "",
        *lines,
        "",
        "Você recebe este aviso porque o ligou no estoque desta unidade.",
    ]
    return EmailMessage(
        to=to, subject=f"Estoque para repor: {unit}", body_text="\n".join(body) + "\n"
    )


def _amount(amount: Decimal, measure: Measure) -> str:
    text = str(measure.at_scale(amount)).replace(".", ",")
    return f"{text} {MEASURE_LABELS[measure]}"


def _one_line(text: str) -> str:
    """Nome digitado com quebra de linha não vira cabeçalho nem linha falsa do e-mail."""
    return " ".join(text.split())


def _failure(exc: Exception) -> str:
    kind = type(exc)
    return f"{kind.__module__}.{kind.__qualname__}"
