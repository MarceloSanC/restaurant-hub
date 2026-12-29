"""O link do mapa: o endereço codificado, e mais nada."""

from urllib.parse import parse_qs, urlsplit

import pytest

from restaurant_hub.features.delivery.domain.services.map_link import map_link

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "address",
    [
        "Rua das Flores, 10",
        "Av. São João & Cia, nº 5 #2",
        "Rua A+B, 100% x=1?&api=2",
        "R/B\nfundos",
    ],
)
def test_o_endereco_inteiro_vira_o_destino_e_nao_vaza_para_outro_parametro(address: str) -> None:
    url = urlsplit(map_link(address))

    assert (url.scheme, url.netloc, url.path, url.fragment) == (
        "https",
        "www.google.com",
        "/maps/dir/",
        "",
    )
    assert parse_qs(url.query, strict_parsing=True) == {"api": ["1"], "destination": [address]}
