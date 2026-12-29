"""O comando contra o Postgres, com a configuração de produção: só o vencido é apagado."""

from datetime import UTC, datetime, timedelta

import erase_delivery_customer_data as script
import pytest
from sqlalchemy import Engine

from restaurant_hub.features.delivery.adapters.out.postgres.delivery_repository import (
    PostgresDeliveryRepository,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import DeliveryId
from tests.unit.features.delivery.domain.support import T1, U1, delivery

pytestmark = pytest.mark.integration


def test_apaga_o_vencido_e_repetir_devolve_zero(
    banco_limpo: Engine,
    database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "segredo-de-teste-com-mais-de-32-caracteres")
    now = datetime.now(UTC)
    repository = PostgresDeliveryRepository(banco_limpo)
    # 90 dias escritos à mão: mudar o prazo tem de reprovar aqui e no documento.
    repository.add(delivery("vencida", created_at=now - timedelta(days=90, minutes=1)))
    repository.add(delivery("recente", created_at=now - timedelta(days=89, hours=23)))

    assert (script.main(), script.main()) == (0, 0)

    assert capsys.readouterr().out.splitlines() == [
        "Dado de cliente apagado em 1 entrega(s).",
        "Dado de cliente apagado em 0 entrega(s).",
    ]
    expired = repository.find_by_id(T1, U1, DeliveryId("vencida"))
    recent = repository.find_by_id(T1, U1, DeliveryId("recente"))
    assert expired is not None
    assert recent is not None
    assert (expired.customer, expired.note) == (None, None)
    assert recent.customer is not None
