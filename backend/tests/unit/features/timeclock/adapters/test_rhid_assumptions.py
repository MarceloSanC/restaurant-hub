"""As suposições sobre o RHiD (Stage 7.3): cada uma espera um item de `attendance.md` §8."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from restaurant_hub.features.timeclock.adapters.out.controlid.assumptions import (
    afd_query,
    decode_afd,
    last_sync_instant,
)

pytestmark = pytest.mark.unit

_SAO_PAULO = ZoneInfo("America/Sao_Paulo")


@pytest.mark.parametrize(
    ("body", "charset", "expected"),
    [
        ("1JOSÉ".encode("iso-8859-1"), None, "1JOSÉ"),
        ("1JOSÉ".encode(), "utf-8", "1JOSÉ"),
        (b"\xef\xbb\xbf1", None, "1"),
        ('"1JOSÉ\\r\\n2"'.encode(), "utf-8", "1JOSÉ\r\n2"),
        (b"1", "charset-que-nao-existe", "1"),
        (b"", None, ""),
        (b'"sem fim', None, None),
    ],
)
def test_v4_texto_puro_ou_json(body: bytes, charset: str | None, expected: str | None) -> None:
    assert decode_afd(body, charset) == expected


def test_v6_pede_o_proprio_cursor_e_nenhuma_data() -> None:
    assert afd_query(55, 10, 100) == {"idEquipamento": 55, "nsrInicial": 10, "limit": 100}
    assert afd_query(55, None, 100)["nsrInicial"] == 0


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-12-28T12:00:00-03:00", "2026-12-28T12:00:00-03:00"),
        # Sem fuso: a leitura mais antiga. A oeste de Greenwich, é a em UTC.
        ("2026-12-28T12:00:00.1234567", "2026-12-28T12:00:00.123456+00:00"),
    ],
)
def test_v8_ultima_comunicacao(raw: str, expected: str) -> None:
    assert last_sync_instant(raw, _SAO_PAULO) == datetime.fromisoformat(expected)


def test_v8_sem_fuso_a_leste_vale_o_relogio_da_unidade() -> None:
    moment = last_sync_instant("2026-12-28T12:00:00", ZoneInfo("Asia/Tokyo"))
    assert moment == datetime.fromisoformat("2026-12-28T12:00:00+09:00")


@pytest.mark.parametrize("raw", [None, 0, "", "ontem", "0001-01-01T00:00:00"])
def test_v8_desconhecida(raw: object) -> None:
    assert last_sync_instant(raw, _SAO_PAULO) is None
