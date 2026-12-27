"""As rotas da configuração de escala do restaurante pela app FastAPI (Stage 4.8, ADR 4.8.0001).

`GET`/`PUT /scheduling-settings` sobre os fakes: o contrato do frontend (calendário com
`HH:MM`, validação por política, `expected_version` e `version`), a autorização do
restaurante inteiro pela borda e pelo use case, o 409 otimista e o que a borda recusa.
"""

import copy
from collections.abc import AsyncIterator
from http import HTTPStatus
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from restaurant_hub.features.scheduling.adapters.inbound.http import router as router_module
from tests.unit.features.scheduling.adapters.http_support import API, Ambiente, bearer
from tests.unit.features.scheduling.application.conftest import T1

pytestmark = pytest.mark.unit

_URL = f"{API}/scheduling-settings"
_DONO = bearer("user-ger")

_REGRA_WARN = {"enabled": True, "mode": "warn"}
_POLITICAS = (
    "overlap",
    "rest_between_shifts",
    "daily_cap",
    "weekly_cap",
    "workload",
    "function_mismatch",
    "over_coverage",
    "break_divergence",
)
_DEFAULTS: dict[str, Any] = {
    "calendar": {"week_start": "monday", "day_cutoff": "05:00"},
    "validation": {
        **{p: dict(_REGRA_WARN) for p in _POLITICAS},
        "overlap": {"enabled": True, "mode": "block"},
        "min_rest_minutes": 660,
        "daily_cap_minutes": 600,
        "weekly_cap_minutes": 2640,
        "workload_tolerance_minutes": 0,
        "workload_direction": "excess",
    },
    "notify_on_publish": False,
}


def _corpo(**alteracoes: object) -> dict[str, Any]:
    corpo = copy.deepcopy(_DEFAULTS)
    corpo["calendar"] = {"week_start": "wednesday", "day_cutoff": "06:30"}
    corpo["validation"]["daily_cap"] = {"enabled": False, "mode": "block"}
    corpo["validation"]["min_rest_minutes"] = 600
    corpo["notify_on_publish"] = True
    corpo["expected_version"] = 0
    corpo.update(alteracoes)
    return corpo


@pytest.fixture
def ambiente() -> Ambiente:
    return Ambiente()


@pytest.fixture
async def client(ambiente: Ambiente) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=ambiente.app), base_url="http://t") as c:
        yield c


async def test_get_sem_configuracao_gravada_devolve_os_defaults_na_versao_0(
    client: AsyncClient,
) -> None:
    resposta = await client.get(_URL, headers=_DONO)
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    assert resposta.json() == {**_DEFAULTS, "version": 0}


async def test_put_grava_e_o_get_seguinte_le_a_gravada(client: AsyncClient) -> None:
    gravada = await client.put(_URL, json=_corpo(), headers=_DONO)
    assert gravada.status_code == HTTPStatus.OK, gravada.text
    esperado = {k: v for k, v in _corpo().items() if k != "expected_version"}
    assert gravada.json() == {**esperado, "version": 1}
    lida = await client.get(_URL, headers=_DONO)
    assert lida.json() == gravada.json()


async def test_put_sobre_versao_vencida_e_409_com_as_versoes(client: AsyncClient) -> None:
    await client.put(_URL, json=_corpo(), headers=_DONO)
    recusa = await client.put(_URL, json=_corpo(), headers=_DONO)
    assert recusa.status_code == HTTPStatus.CONFLICT
    corpo = recusa.json()
    assert (corpo["type"], corpo["code"]) == (
        "scheduling_error",
        "scheduling_settings_version_conflict",
    )
    assert (corpo["expected_version"], corpo["current_version"]) == (0, 1)
    assert "changed_neighbour_id" not in corpo


@pytest.mark.parametrize("ligado", [True, False])
async def test_notify_on_publish_e_gravado_e_lido(client: AsyncClient, ligado: bool) -> None:
    """Stage 4.6 (ADR 4.6.0001): a flag deixa de ser ignorada e viaja nos dois sentidos."""
    gravada = await client.put(_URL, json=_corpo(notify_on_publish=ligado), headers=_DONO)
    assert gravada.status_code == HTTPStatus.OK, gravada.text
    assert gravada.json()["notify_on_publish"] is ligado
    lida = await client.get(_URL, headers=_DONO)
    assert lida.json()["notify_on_publish"] is ligado


# --- acesso: o restaurante inteiro, pela borda e pelo use case ----------------------------------


@pytest.mark.parametrize(
    ("metodo", "permissao"),
    # Ler é de todo papel do restaurante; gravar, só do dono (issue #319).
    [("GET", "view_schedule_settings"), ("PUT", "manage_schedule_settings")],
)
async def test_a_rota_autoriza_o_restaurante_e_o_use_case_autoriza_de_novo(
    ambiente: Ambiente, client: AsyncClient, metodo: str, permissao: str
) -> None:
    corpo = _corpo() if metodo == "PUT" else None
    resposta = await client.request(metodo, _URL, json=corpo, headers=_DONO)
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    autorizacoes = [c for c in ambiente.world.guard.calls if c.startswith("authorize")]
    assert autorizacoes == [
        f"authorize_tenant({permissao},None)",
        f"authorize_tenant({permissao},{T1})",
    ]


@pytest.mark.parametrize("metodo", ["GET", "PUT"])
async def test_sem_a_permissao_do_restaurante_e_403_e_nada_e_lido(
    ambiente: Ambiente, client: AsyncClient, metodo: str
) -> None:
    ambiente.world.guard.tenant_grants.clear()
    corpo = _corpo() if metodo == "PUT" else None
    resposta = await client.request(metodo, _URL, json=corpo, headers=_DONO)
    assert resposta.status_code == HTTPStatus.FORBIDDEN
    assert ambiente.world.config.calls == []


@pytest.mark.parametrize("metodo", ["GET", "PUT"])
async def test_sem_credencial_e_401_antes_de_tudo(
    ambiente: Ambiente, client: AsyncClient, metodo: str
) -> None:
    resposta = await client.request(metodo, _URL, json={"lixo": 1} if metodo == "PUT" else None)
    assert resposta.status_code == HTTPStatus.UNAUTHORIZED
    assert ambiente.world.guard.calls == ["authenticate"]


# --- o que a borda recusa ----------------------------------------------------------------------


def _com_validacao(**campos: object) -> dict[str, Any]:
    corpo = _corpo()
    corpo["validation"].update(campos)
    return corpo


def _com_calendario(**campos: object) -> dict[str, Any]:
    corpo = _corpo()
    corpo["calendar"].update(campos)
    return corpo


# Valor de tipo certo que o domínio (ou o teto da coluna) recusa: corpo de scheduling, `code`
# próprio, e só depois de autorizar.
_VALORES_RECUSADOS = {
    "corte-sem-zero": (_com_calendario(day_cutoff="5:00"), "invalid_day_cutoff"),
    "corte-24h": (_com_calendario(day_cutoff="24:00"), "invalid_day_cutoff"),
    "corte-com-segundos": (_com_calendario(day_cutoff="05:00:30"), "invalid_day_cutoff"),
    "dia-desconhecido": (_com_calendario(week_start="feriado"), "invalid_weekday"),
    "limite-acima-do-integer": (
        _com_validacao(daily_cap_minutes=2_147_483_648),
        "invalid_validation_config",
    ),
    "limite-negativo": (_com_validacao(min_rest_minutes=-1), "invalid_validation_config"),
    "teto-diario-zero": (_com_validacao(daily_cap_minutes=0), "invalid_validation_config"),
    "teto-semanal-zero": (_com_validacao(weekly_cap_minutes=0), "invalid_validation_config"),
    "modo-desconhecido": (
        _com_validacao(overlap={"enabled": True, "mode": "deny"}),
        "invalid_validation_config",
    ),
    "direcao-desconhecida": (
        _com_validacao(workload_direction="deficit"),
        "invalid_validation_config",
    ),
    "versao-negativa": (_corpo(expected_version=-1), "invalid_schedule_request"),
    "versao-no-teto-do-integer": (
        _corpo(expected_version=2_147_483_647),
        "invalid_schedule_request",
    ),
}


@pytest.mark.parametrize("caso", sorted(_VALORES_RECUSADOS))
async def test_valor_recusado_e_422_de_scheduling_e_nada_e_gravado(
    ambiente: Ambiente, client: AsyncClient, caso: str
) -> None:
    corpo, code = _VALORES_RECUSADOS[caso]
    resposta = await client.put(_URL, json=corpo, headers=_DONO)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, resposta.text
    assert (resposta.json()["type"], resposta.json()["code"]) == ("scheduling_error", code)
    assert "save_settings" not in ambiente.world.config.calls


@pytest.mark.parametrize("caso", sorted(_VALORES_RECUSADOS))
async def test_sem_permissao_o_valor_recusado_e_403_e_nao_422(
    ambiente: Ambiente, client: AsyncClient, caso: str
) -> None:
    """Autorizar antes de converter (ADR 3.6.0002): o valor não vaza o contrato a quem não pode."""
    ambiente.world.guard.tenant_grants.clear()
    corpo, _ = _VALORES_RECUSADOS[caso]
    resposta = await client.put(_URL, json=corpo, headers=_DONO)
    assert resposta.status_code == HTTPStatus.FORBIDDEN


# Forma errada (tipo, campo a mais ou ausente): 422 do framework, como nos outros corpos.
@pytest.mark.parametrize(
    "corpo",
    [
        _com_calendario(timezone="America/Sao_Paulo"),
        _com_validacao(min_rest_minutes=True),
        _com_validacao(min_rest_minutes=1.5),
        _com_validacao(overlap={"enabled": "sim", "mode": "block"}),
        _com_validacao(unavailability={"enabled": False, "mode": "warn"}),
        _corpo(expected_version="1"),
        {k: v for k, v in _corpo().items() if k != "expected_version"},
        _corpo(notify_on_publish="true"),
        _corpo(notify_on_publish=1),
        {k: v for k, v in _corpo().items() if k != "notify_on_publish"},
    ],
    ids=[
        "campo-a-mais-no-calendario",
        "limite-bool",
        "limite-float",
        "enabled-texto",
        "indisponibilidade-nao-e-configuravel",
        "versao-texto",
        "sem-versao",
        "aviso-texto",
        "aviso-inteiro",
        "sem-aviso",
    ],
)
async def test_corpo_de_forma_errada_e_422_e_nada_e_gravado(
    ambiente: Ambiente, client: AsyncClient, corpo: dict[str, Any]
) -> None:
    resposta = await client.put(_URL, json=corpo, headers=_DONO)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, resposta.text
    assert "save_settings" not in ambiente.world.config.calls


def test_os_provedores_da_configuracao_falham_alto_sem_wiring() -> None:
    for provedor in (
        router_module._get_get_scheduling_settings,
        router_module._get_update_scheduling_settings,
    ):
        with pytest.raises(RuntimeError, match="composition root"):
            provedor()
