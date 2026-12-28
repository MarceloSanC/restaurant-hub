"""Leitor do AFD 671 (Stage 7.3): leiautes, integridade e linhas estragadas."""

import pytest

from restaurant_hub.features.timeclock.adapters.out.controlid.afd import (
    AfdFile,
    crc16_kermit,
    parse_afd,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    LineIssueReason,
)
from tests.fakes.features.timeclock import afd_builder as build

pytestmark = pytest.mark.unit

_AT = "2026-12-20T15:58"


def _reasons(afd: AfdFile) -> list[tuple[LineIssueReason, int | None, int | None]]:
    return [(i.reason, i.line_number, i.sequence) for i in afd.issues]


def _flip_last(line: str) -> str:
    return line[:-1] + ("0" if line[-1] != "0" else "1")


def test_o_crc_e_o_do_exemplo_do_leiaute() -> None:
    assert f"{crc16_kermit(b'123456789'):04X}" == "2189"
    assert build.crc("123456789") == "2189"


def test_as_linhas_montadas_tem_o_tamanho_do_leiaute() -> None:
    """O montador dos testes erra junto com o leitor se ninguém o conferir."""
    lines = [
        build.header(),
        build.punch3(1, _AT),
        build.employee5(1),
        build.event6(1),
        build.punch7(1, _AT),
        build.trailer([]),
    ]
    assert [len(line) for line in lines] == [302, 50, 118, 36, 137, 64]


@pytest.mark.parametrize("version", ["003", "004"])
def test_le_o_tipo_3_do_rep_c_e_do_rep_a(version: str) -> None:
    afd = parse_afd(build.afd(build.punch3(7, _AT), head=build.header(version=version)))

    (punch,) = afd.punches
    assert (punch.sequence, punch.punched_at.isoformat(), punch.cpf) == (
        7,
        "2026-12-20T15:58:00-03:00",
        build.CPF_ANA,
    )
    assert afd.issues == ()
    assert afd.complete
    assert afd.generated_at is not None
    assert afd.generated_at.isoformat() == "2026-12-28T18:00:00-03:00"


def test_le_o_tipo_7_do_rep_p_com_a_cadeia_de_hash() -> None:
    first = build.punch7(1, _AT)
    second = build.punch7(3, "2026-12-20T20:00", build.CPF_BRUNO, previous_hash=first[73:])

    afd = parse_afd(build.afd(first, build.event6(2), second))

    assert [(p.sequence, p.cpf) for p in afd.punches] == [(1, build.CPF_ANA), (3, build.CPF_BRUNO)]
    assert afd.issues == ()


def test_hash_que_nao_confere_avisa_uma_vez_e_mantem_as_marcacoes() -> None:
    lines = [build.punch7(n, _AT, previous_hash="f" * 64) for n in (1, 2, 3)]

    afd = parse_afd(build.afd(*lines))

    assert [p.sequence for p in afd.punches] == [1, 2, 3]
    assert _reasons(afd) == [(LineIssueReason.INTEGRITY_NOT_CONFIRMED, 3, 2)]


@pytest.mark.parametrize("cpf_field", ["001234567890", "01234567890 "])
def test_o_cpf_vale_com_zero_a_esquerda_ou_espaco_a_direita(cpf_field: str) -> None:
    """MTE, Perguntas e Respostas sobre a Portaria 671, nº 50."""
    line = build.with_crc(f"0000000013{_AT}:00-0300{cpf_field}")

    assert [p.cpf for p in parse_afd(build.afd(line)).punches] == [build.CPF_ANA]


def test_crc_errado_recusa_a_linha_e_le_as_outras() -> None:
    lines = [build.punch3(n, _AT) for n in (1, 2, 3)]
    lines[1] = _flip_last(lines[1])

    afd = parse_afd(build.afd(*lines))

    assert [p.sequence for p in afd.punches] == [1, 3]
    assert _reasons(afd) == [(LineIssueReason.CHECKSUM_MISMATCH, 3, 2)]
    assert [afd.last_sequence] == [3]


def test_algoritmo_de_crc_desconhecido_avisa_e_mantem_as_marcacoes() -> None:
    """O leiaute não diz qual CRC-16 o REP-C usa: nem o cabeçalho confere com o KERMIT."""
    lines = [_flip_last(build.punch3(n, _AT)) for n in (1, 2)]

    afd = parse_afd(build.afd(*lines, head=_flip_last(build.header())))

    assert [p.sequence for p in afd.punches] == [1, 2]
    assert _reasons(afd) == [(LineIssueReason.INTEGRITY_NOT_CONFIRMED, 1, None)]


@pytest.mark.parametrize(
    ("line", "reason", "sequence"),
    [
        pytest.param("lixo", LineIssueReason.MALFORMED, None, id="texto solto"),
        pytest.param("0000000023", LineIssueReason.MALFORMED, 2, id="linha cortada"),
        pytest.param(build.punch3(0, _AT), LineIssueReason.MALFORMED, None, id="NSR zero"),
        pytest.param(
            build.punch3(2, "2026-13-40T15:58"), LineIssueReason.MALFORMED, 2, id="data impossível"
        ),
        pytest.param(
            build.punch3(2, "20/12/2026 15:58"),
            LineIssueReason.MALFORMED,
            2,
            id="data em outra forma",
        ),
        pytest.param(
            build.punch3(2, _AT, "1234567890A"),
            LineIssueReason.MALFORMED,
            2,
            id="documento com letra",
        ),
        pytest.param(
            build.punch3(2, _AT, "0" * 11), LineIssueReason.MISSING_PERSON, 2, id="documento zerado"
        ),
        pytest.param("0000000028" + "x" * 30, LineIssueReason.UNKNOWN_RECORD_TYPE, 2, id="tipo 8"),
        pytest.param(build.header(), LineIssueReason.MALFORMED, None, id="segundo cabeçalho"),
    ],
)
def test_linha_estragada_e_relatada_e_nao_derruba_as_outras(
    line: str, reason: LineIssueReason, sequence: int | None
) -> None:
    afd = parse_afd(build.afd(build.punch3(1, _AT), line, build.punch3(3, _AT)))

    assert [p.sequence for p in afd.punches] == [1, 3]
    assert (reason, 3, sequence) in _reasons(afd)


def test_linha_estragada_no_fim_nao_move_o_cursor() -> None:
    bad = _flip_last(build.punch3(999_999_998, _AT))

    assert parse_afd(build.afd(build.punch3(1, _AT), bad)).last_sequence == 1


def test_linha_integra_sem_pessoa_move_o_cursor() -> None:
    afd = parse_afd(build.afd(build.punch3(1, _AT), build.punch3(2, _AT, "0" * 11)))

    assert [afd.last_sequence] == [2]


def test_registro_que_nao_e_marcacao_e_ignorado_e_move_o_cursor() -> None:
    afd = parse_afd(build.afd(build.punch3(1, _AT), build.employee5(2), build.event6(3)))

    assert [p.sequence for p in afd.punches] == [1]
    assert afd.issues == ()
    assert [afd.last_sequence] == [3]


def test_mesmo_nsr_igual_conta_uma_vez_e_diferente_vale_o_primeiro() -> None:
    first = build.punch3(1, _AT)
    other = build.punch3(1, _AT, build.CPF_BRUNO)

    afd = parse_afd(build.afd(first, first, other))

    assert [p.cpf for p in afd.punches] == [build.CPF_ANA]
    assert _reasons(afd) == [(LineIssueReason.SEQUENCE_CONFLICT, 4, 1)]


def test_fora_de_ordem_sai_em_ordem() -> None:
    afd = parse_afd(build.afd(*(build.punch3(n, _AT) for n in (3, 1, 2))))

    assert [p.sequence for p in afd.punches] == [1, 2, 3]


def test_arquivo_cortado_no_meio_e_incompleto() -> None:
    whole = build.afd(build.punch3(1, _AT), build.punch3(2, _AT))
    cut = whole[: whole.index("\r\n0000000023") + 20]

    afd = parse_afd(cut)

    assert not afd.complete
    assert [p.sequence for p in afd.punches] == [1]
    assert [afd.last_sequence] == [1]
    assert (LineIssueReason.INCOMPLETE_FILE, None, None) in _reasons(afd)


def test_contagem_do_trailer_que_nao_bate_e_incompleto() -> None:
    lines = [build.punch3(1, _AT), build.punch3(2, _AT)]
    text = "\r\n".join([build.header(), lines[0], build.trailer(lines)])

    assert _reasons(parse_afd(text)) == [(LineIssueReason.INCOMPLETE_FILE, None, None)]


@pytest.mark.parametrize(
    "head", [build.header(version="005"), build.header(generated_at="?" * 24), "0000000001"]
)
def test_cabecalho_estragado_avisa_e_nao_impede_as_marcacoes(head: str) -> None:
    afd = parse_afd(build.afd(build.punch3(1, _AT), head=head))

    assert [p.sequence for p in afd.punches] == [1]
    assert afd.generated_at is None
    assert _reasons(afd) == [(LineIssueReason.MALFORMED, 1, None)]


def test_assinatura_que_nao_se_confere_gera_aviso() -> None:
    afd = parse_afd(build.afd(build.punch3(1, _AT), signature="QmFzZTY0" * 12 + "ABCD"))

    assert [p.sequence for p in afd.punches] == [1]
    assert _reasons(afd) == [(LineIssueReason.INTEGRITY_NOT_CONFIRMED, 4, None)]


def test_leiaute_antigo_nao_e_lido_e_nao_some() -> None:
    """Portaria 1510: data e hora sem fuso, 34 posições."""
    afd = parse_afd("0000000013201220261558012345678901\r\n")

    assert afd.punches == ()
    assert afd.last_sequence is None
    assert (LineIssueReason.MALFORMED, 1, 1) in _reasons(afd)


@pytest.mark.parametrize("text", ["", "\r\n", "<html>manutenção</html>", '{"code": 1}'])
def test_o_que_nao_e_afd_nao_e_reconhecido(text: str) -> None:
    assert not parse_afd(text).recognized


def test_o_cpf_nao_aparece_no_repr() -> None:
    assert build.CPF_ANA not in repr(parse_afd(build.afd(build.punch3(1, _AT))))
