"""`RhidTimeRecordSource` contra o servidor falso em loopback (Stage 7.3).

O que as leis do port já cobrem está em `tests/contract/features/timeclock/`; aqui fica o
que é do RHiD: rotas, repetição, respostas fora da forma e segredo. Não usa banco.
"""

import json
import logging
import traceback
from collections.abc import Iterator
from dataclasses import replace

import pytest

from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_client import (
    AfdRoute,
    RhidClient,
    RhidCredentials,
)
from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_time_record_source import (
    RhidSourceConfig,
    RhidTimeRecordSource,
    rep_p_equipment_id,
)
from restaurant_hub.features.timeclock.application.errors import (
    TimeRecordSourceCredentialsRefusedError,
    TimeRecordSourceError,
    TimeRecordSourceUnavailableError,
    TimeRecordSourceUnexpectedAnswerError,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    ClockSourceRef,
    LineIssueReason,
)
from tests.fakes.features.timeclock import afd_builder as afd
from tests.fakes.features.timeclock.rhid_server import (
    EMAIL,
    EQUIPMENT_ID,
    PASSWORD,
    TOKEN,
    RhidState,
    ScriptedAnswer,
    rhid_server,
)

pytestmark = pytest.mark.integration

_AFD = "/report/afd/download671"
_COLLECTOR = "/report/afd_coletor_marcacao/download671"
_AT = "2026-12-20T15:58"
_KEY = b"chave-secreta-das-pessoas-0123456789"
_SOURCE = ClockSourceRef("tenant-a", "clock-1", "America/Sao_Paulo")
_CONFIG = RhidSourceConfig(RhidCredentials(EMAIL, PASSWORD), EQUIPMENT_ID)
_SYNCED = [{"id": EQUIPMENT_ID, "lastSyncDate": "2026-12-28T12:00:00-03:00"}]


@pytest.fixture
def rhid() -> Iterator[RhidState]:
    state = RhidState(lines=[afd.punch3(n, _AT) for n in (1, 2, 3)], devices=list(_SYNCED))
    with rhid_server(state):
        yield state


def _source(  # noqa: PLR0913 — só opções, todas com default
    state: RhidState,
    config: RhidSourceConfig = _CONFIG,
    *,
    page_limit: int = 100,
    max_body_bytes: int = 1_000_000,
    timeout_seconds: float = 5,
    sleeps: list[float] | None = None,
) -> RhidTimeRecordSource:
    return RhidTimeRecordSource(
        client=RhidClient(
            base_url=state.base_url,
            timeout_seconds=timeout_seconds,
            max_body_bytes=max_body_bytes,
            sleep=(sleeps if sleeps is not None else []).append,
        ),
        resolve_config=lambda _: config,
        person_key=_KEY,
        page_limit=page_limit,
    )


# --- o pedido ------------------------------------------------------------------------------


def test_le_o_equipamento_pela_rota_configurada(rhid: RhidState) -> None:
    config = replace(_CONFIG, equipment_id=rep_p_equipment_id(1), route=AfdRoute.COLLECTOR)

    _source(rhid, config).fetch_after(_SOURCE, 2)

    assert rhid.requests[-1] == (
        _COLLECTOR,
        {"idEquipamento": "99000001", "nsrInicial": "2", "limit": "100"},
    )


@pytest.mark.parametrize(("domain", "extra"), [(None, {}), ("rede", {"domain": "rede"})])
def test_o_login_leva_o_dominio_so_quando_existe(
    rhid: RhidState, domain: str | None, extra: dict[str, str]
) -> None:
    config = replace(_CONFIG, credentials=RhidCredentials(EMAIL, PASSWORD, domain))

    _source(rhid, config).list_people(_SOURCE)

    assert rhid.logins == [{"email": EMAIL, "password": PASSWORD, **extra}]


def test_so_usa_rotas_de_leitura_e_nunca_a_da_biometria(rhid: RhidState) -> None:
    source = _source(rhid)
    source.fetch_after(_SOURCE, None)
    source.list_people(_SOURCE)

    assert rhid.paths() == ["/login", "/device", _AFD, "/login", "/person"]


@pytest.mark.parametrize("as_json", [False, True])
@pytest.mark.parametrize("exclusive", [False, True])
def test_as_variantes_nao_documentadas_dao_o_mesmo_resultado(
    rhid: RhidState, as_json: bool, exclusive: bool
) -> None:
    """V4 (texto ou JSON) e V6 (`nsrInicial` inclusivo ou exclusivo)."""
    rhid.afd_as_json, rhid.first_nsr_is_exclusive = as_json, exclusive

    batch = _source(rhid).fetch_after(_SOURCE, 1)

    assert [r.sequence for r in batch.records] == [2, 3]
    assert batch.issues == ()


# --- a página e o arquivo ------------------------------------------------------------------


def test_pagina_cheia_so_de_linhas_estragadas_nao_vira_laco(rhid: RhidState) -> None:
    rhid.lines = [afd.punch3(1, _AT), *("00000000" + str(n) + "3 cortada" for n in (2, 3, 4))]

    with pytest.raises(TimeRecordSourceUnexpectedAnswerError):
        _source(rhid, page_limit=3).fetch_after(_SOURCE, 1)


def test_resposta_vazia_nao_move_o_cursor_nem_da_cobertura(rhid: RhidState) -> None:
    rhid.scripted[_AFD] = [ScriptedAnswer(200, b"")]

    batch = _source(rhid).fetch_after(_SOURCE, 9)

    assert (batch.records, batch.last_sequence, batch.covered_until) == ((), 9, None)
    assert [i.reason for i in batch.issues] == [LineIssueReason.INCOMPLETE_FILE]


def test_arquivo_sem_trailer_entrega_o_lido_sem_cobertura(rhid: RhidState) -> None:
    body = f"{afd.header()}\r\n{afd.punch3(1, _AT)}\r\n".encode()
    rhid.scripted[_AFD] = [ScriptedAnswer(200, body)]

    batch = _source(rhid).fetch_after(_SOURCE, None)

    assert [r.sequence for r in batch.records] == [1]
    assert batch.covered_until is None


@pytest.mark.parametrize("body", [b"<html>manutencao</html>", b'{"code": 1}', b'"quebrado'])
def test_o_que_nao_e_afd_e_erro(rhid: RhidState, body: bytes) -> None:
    rhid.scripted[_AFD] = [ScriptedAnswer(200, body)]

    with pytest.raises(TimeRecordSourceUnexpectedAnswerError):
        _source(rhid).fetch_after(_SOURCE, None)


# --- a cobertura ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("devices", "expected"),
    [
        pytest.param(_SYNCED, "2026-12-28T12:00:00-03:00", id="relogio mais antigo que o arquivo"),
        pytest.param(
            [{"id": EQUIPMENT_ID, "lastSyncDate": "2026-12-28T19:00:00-03:00"}],
            "2026-12-28T18:00:00-03:00",
            id="arquivo mais antigo que o relogio",
        ),
        pytest.param([{"id": EQUIPMENT_ID, "lastSyncDate": None}], None, id="nunca sincronizou"),
        pytest.param(
            [{"id": 99, "lastSyncDate": "2026-12-28T12:00:00Z"}], None, id="outro relogio"
        ),
        pytest.param([], None, id="sem relogio"),
    ],
)
def test_coberto_ate_a_mais_antiga_das_duas(
    rhid: RhidState, devices: list[dict[str, object]], expected: str | None
) -> None:
    rhid.devices = devices

    covered = _source(rhid).fetch_after(_SOURCE, None).covered_until

    assert (covered and covered.isoformat()) == expected


def test_com_dois_relogios_vale_o_mais_atrasado(rhid: RhidState) -> None:
    rhid.devices = [
        {"id": 7, "lastSyncDate": "2026-12-28T12:00:00-03:00"},
        {"id": 8, "lastSyncDate": "2026-12-27T09:00:00-03:00"},
    ]
    config = replace(
        _CONFIG, equipment_id=rep_p_equipment_id(1), clock_device_ids=frozenset({7, 8})
    )

    covered = _source(rhid, config).fetch_after(_SOURCE, None).covered_until

    assert covered is not None
    assert covered.isoformat() == "2026-12-27T09:00:00-03:00"


def test_sem_acesso_aos_relogios_as_marcacoes_vem_assim_mesmo(
    rhid: RhidState, caplog: pytest.LogCaptureFixture
) -> None:
    rhid.scripted["/device"] = [ScriptedAnswer(401)]

    batch = _source(rhid).fetch_after(_SOURCE, None)

    assert [r.sequence for r in batch.records] == [1, 2, 3]
    assert batch.covered_until is None
    assert "sem a última comunicação" in caplog.text


# --- falhas --------------------------------------------------------------------------------


def test_falha_passageira_e_repetida_com_espera_crescente(rhid: RhidState) -> None:
    rhid.scripted[_AFD] = [ScriptedAnswer(503), ScriptedAnswer(429)]
    sleeps: list[float] = []

    batch = _source(rhid, sleeps=sleeps).fetch_after(_SOURCE, None)

    assert [r.sequence for r in batch.records] == [1, 2, 3]
    assert sleeps == [1.0, 2.0]


def test_resposta_cortada_e_repetida(rhid: RhidState) -> None:
    rhid.scripted[_AFD] = [ScriptedAnswer(200, b"000000000", {"Content-Length": "500"})]

    batch = _source(rhid).fetch_after(_SOURCE, None)

    assert [r.sequence for r in batch.records] == [1, 2, 3]
    assert rhid.paths() == ["/login", "/device", _AFD, _AFD]


def test_esgotadas_as_tentativas_a_fonte_esta_indisponivel(rhid: RhidState) -> None:
    rhid.scripted[_AFD] = [ScriptedAnswer(500) for _ in range(3)]

    with pytest.raises(TimeRecordSourceUnavailableError):
        _source(rhid).fetch_after(_SOURCE, None)
    assert rhid.paths() == ["/login", "/device", _AFD, _AFD, _AFD]


def test_resposta_a_conta_gotas_esgota_o_tempo_total(rhid: RhidState) -> None:
    """Cada byte chega a tempo; é a soma que passa do limite."""
    slow = ScriptedAnswer(200, b"0" * 40, seconds_per_byte=0.05)
    rhid.scripted[_AFD] = [slow, slow, slow]

    with pytest.raises(TimeRecordSourceUnavailableError, match="TimeoutError"):
        _source(rhid, timeout_seconds=0.5).fetch_after(_SOURCE, None)


def test_ninguem_na_porta_e_indisponivel() -> None:
    with rhid_server(RhidState()) as state:
        pass

    with pytest.raises(TimeRecordSourceUnavailableError):
        _source(state).fetch_after(_SOURCE, None)


def test_login_recusado_nao_se_repete(rhid: RhidState) -> None:
    config = replace(_CONFIG, credentials=RhidCredentials(EMAIL, "errada"))

    with pytest.raises(TimeRecordSourceCredentialsRefusedError):
        _source(rhid, config).fetch_after(_SOURCE, None)
    assert rhid.paths() == ["/login"]


@pytest.mark.parametrize(
    ("path", "answer", "error"),
    [
        (_AFD, ScriptedAnswer(401), TimeRecordSourceCredentialsRefusedError),
        (_AFD, ScriptedAnswer(400), TimeRecordSourceUnexpectedAnswerError),
        (_AFD, ScriptedAnswer(404), TimeRecordSourceUnexpectedAnswerError),
        (
            "/login",
            ScriptedAnswer(200, b'{"accessToken": null}'),
            TimeRecordSourceCredentialsRefusedError,
        ),
        (
            "/login",
            ScriptedAnswer(200, b'{"accessToken": "a\\r\\nb"}'),
            TimeRecordSourceUnexpectedAnswerError,
        ),
        ("/login", ScriptedAnswer(200, b"nada"), TimeRecordSourceUnexpectedAnswerError),
    ],
)
def test_cada_recusa_vira_o_seu_erro(
    rhid: RhidState, path: str, answer: ScriptedAnswer, error: type[TimeRecordSourceError]
) -> None:
    rhid.scripted[path] = [answer]

    with pytest.raises(error):
        _source(rhid).fetch_after(_SOURCE, None)


def test_redirecionamento_nao_e_seguido(rhid: RhidState) -> None:
    with rhid_server(RhidState()) as elsewhere:
        rhid.scripted[_AFD] = [ScriptedAnswer(302, b"", {"Location": elsewhere.base_url + _AFD})]

        with pytest.raises(TimeRecordSourceUnexpectedAnswerError):
            _source(rhid).fetch_after(_SOURCE, None)

    assert elsewhere.requests == []


def test_resposta_grande_demais_e_recusada(rhid: RhidState) -> None:
    rhid.scripted[_AFD] = [ScriptedAnswer(200, b"0" * 2000)]

    with pytest.raises(TimeRecordSourceUnexpectedAnswerError):
        _source(rhid, max_body_bytes=1000).fetch_after(_SOURCE, None)


@pytest.mark.parametrize(
    "result",
    [
        {"totalRecords": 2, "records": [{"id": 1, "cpf": 1, "name": "Ana"}]},
        {"totalRecords": 1, "records": ["Ana"]},
        {"totalRecords": 0},
    ],
)
def test_lista_de_pessoas_incompleta_ou_em_outra_forma_e_erro(
    rhid: RhidState, result: dict[str, object]
) -> None:
    rhid.scripted["/person"] = [ScriptedAnswer(200, json.dumps(result).encode())]

    with pytest.raises(TimeRecordSourceUnexpectedAnswerError):
        _source(rhid).list_people(_SOURCE)


# --- configuração --------------------------------------------------------------------------


def test_http_fora_do_loopback_e_recusado() -> None:
    with pytest.raises(ValueError, match="https"):
        RhidClient(base_url="http://rhid.exemplo.com")


def test_chave_curta_e_recusada_sem_ser_citada(rhid: RhidState) -> None:
    with pytest.raises(ValueError, match="32") as error:
        RhidTimeRecordSource(
            client=RhidClient(), resolve_config=lambda _: None, person_key=b"curta-demais"
        )
    assert "curta-demais" not in str(error.value)


# --- dado pessoal e segredo ----------------------------------------------------------------


def test_cpf_digitado_no_nome_ou_na_matricula_nao_sai(rhid: RhidState) -> None:
    """Há quem use o CPF como matrícula; a pessoa continua reconhecível pelo nome."""
    cpf = afd.CPF_ANA
    masked = f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"
    rhid.people = [
        {"id": 1, "cpf": int(cpf), "name": f"Ana {masked}", "registration": cpf},
        {"id": 2, "cpf": int(cpf), "name": "Bia", "registration": str(int(cpf))},
        {"id": 3, "cpf": None, "name": "Caio", "registration": masked},
        {"id": 4, "cpf": int(cpf), "name": "Davi", "registration": "000123"},
        {"id": 5, "cpf": int(cpf), "name": cpf, "registration": None},
        {"id": 6, "cpf": None, "name": f"Eva {masked.replace('.', ' ')}", "registration": "7"},
    ]

    people = _source(rhid).list_people(_SOURCE)

    assert [(p.name, p.registration) for p in people] == [
        ("Ana", None),
        ("Bia", None),
        ("Caio", None),
        ("Davi", "000123"),
        ("", None),
        ("Eva", "7"),
    ]


def test_o_codigo_da_pessoa_muda_de_restaurante_para_restaurante(rhid: RhidState) -> None:
    source = _source(rhid)

    one = source.fetch_after(_SOURCE, None).records[0].person_ref
    other = source.fetch_after(replace(_SOURCE, tenant_id="tenant-b"), None).records[0].person_ref

    assert one != other
    assert afd.CPF_ANA not in one


_PIS = "12056412847"


def _secrets() -> tuple[str, ...]:
    return (EMAIL, PASSWORD, TOKEN, _KEY.decode(), afd.CPF_ANA, str(int(afd.CPF_ANA)), _PIS)


def _leaky_answers() -> list[tuple[str, ScriptedAnswer]]:
    """Respostas que devolvem os segredos no corpo, em cada rota e em cada tipo de falha."""
    echo = " ".join(_secrets()).encode()
    in_token = json.dumps({"accessToken": f"{TOKEN}\r\n{PASSWORD}"}).encode()
    return [
        ("/login", ScriptedAnswer(400, echo)),
        ("/login", ScriptedAnswer(200, echo)),
        ("/login", ScriptedAnswer(200, in_token)),
        ("/device", ScriptedAnswer(400, echo)),
        ("/device", ScriptedAnswer(200, echo)),
        (_AFD, ScriptedAnswer(400, echo)),
        (_AFD, ScriptedAnswer(401, echo)),
        (_AFD, ScriptedAnswer(200, b"x" + echo)),
        (_AFD, ScriptedAnswer(302, echo, {"Location": f"http://{TOKEN}/"})),
        ("/person", ScriptedAnswer(200, echo)),
        ("/person", ScriptedAnswer(403, echo)),
    ]


@pytest.mark.parametrize(("path", "answer"), _leaky_answers())
def test_nenhuma_falha_mostra_segredo_nem_documento(
    rhid: RhidState,
    caplog: pytest.LogCaptureFixture,
    path: str,
    answer: ScriptedAnswer,
) -> None:
    caplog.set_level(logging.DEBUG)
    rhid.scripted[path] = [answer]
    source = _source(rhid)

    shown = ""
    try:
        source.list_people(_SOURCE) if path == "/person" else source.fetch_after(_SOURCE, None)
    except TimeRecordSourceError as error:
        shown = "".join(traceback.format_exception(error)) + repr(error)
        assert error.__cause__ is None
        assert error.__context__ is None

    assert shown or path == "/device"
    assert [s for s in _secrets() if s in shown + caplog.text] == []


def test_a_leitura_com_avisos_loga_so_contagens(
    rhid: RhidState, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    rhid.lines = [afd.punch3(1, _AT), afd.punch3(2, _AT)[:-1] + "x", afd.punch3(3, _AT)]
    rhid.people = [{"id": 1, "cpf": int(afd.CPF_ANA), "pis": int(_PIS), "name": "Ana da Silva"}]
    source = _source(rhid)

    batch = source.fetch_after(_SOURCE, None)
    people = source.list_people(_SOURCE)

    assert "checksum_mismatch=1" in caplog.text
    shown = caplog.text + repr((batch, people, _CONFIG, source))
    assert [s for s in (*_secrets(), "Ana da Silva") if s in shown] == []
    assert batch.records[0].person_ref not in shown
