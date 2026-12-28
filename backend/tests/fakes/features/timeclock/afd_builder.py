"""Monta linhas de AFD pelas posições do leiaute 004 (gov.br, 31/07/2026).

O CRC é calculado aqui bit a bit, sem usar o do leitor, e conferido pelo exemplo do próprio
leiaute no teste do leitor. CPFs e nomes são inventados.
"""

import hashlib
from collections import Counter

CPF_ANA = "01234567890"
CPF_BRUNO = "98765432100"
LITERAL_SIGNATURE = "ASSINATURA_DIGITAL_EM_ARQUIVO_P7S".ljust(100)


def crc(text: str) -> str:
    """CRC-16/KERMIT em quatro algarismos hexadecimais."""
    value = 0
    for byte in text.encode("iso-8859-1"):
        value ^= byte
        for _ in range(8):
            value = (value >> 1) ^ 0x8408 if value & 1 else value >> 1
    return f"{value:04X}"


def with_crc(text: str) -> str:
    return text + crc(text)


def header(generated_at: str = "2026-12-28T18:00:00-0300", version: str = "004") -> str:
    """Tipo 1, com 302 posições."""
    return with_crc(
        "000000000"
        + "1"
        + "1"
        + "11222333000181"
        + " " * 14
        + "RESTAURANTE EXEMPLO".ljust(150)
        + "9" * 17
        + "2026-12-01"
        + "2026-12-28"
        + generated_at
        + version
        + "1"
        + "44555666000199"
        + " " * 30
    )


def punch3(sequence: int, at: str, cpf: str = CPF_ANA) -> str:
    """Tipo 3 (REP-C e REP-A), 50 posições. `at` é `AAAA-MM-ddThh:mm`."""
    return with_crc(f"{sequence:09d}3{at}:00-0300{'0' + cpf:<12}")


def punch7(sequence: int, at: str, cpf: str = CPF_ANA, previous_hash: str = "") -> str:
    """Tipo 7 (REP-P), 137 posições, encadeado a `previous_hash`."""
    fields = f"{sequence:09d}7{at}:00-0300{'0' + cpf:<12}{at}:00-0300040"
    return fields + hashlib.sha256((fields + previous_hash).encode()).hexdigest()


def employee5(sequence: int, name: str = "JOSÉ") -> str:
    """Tipo 5 (cadastro de empregado), 118 posições."""
    return with_crc(
        f"{sequence:09d}52026-12-01T09:00:00-0300I0{CPF_ANA}{name:<52}{'':4}{CPF_BRUNO}"
    )


def event6(sequence: int) -> str:
    """Tipo 6 (evento sensível), 36 posições, sem CRC."""
    return f"{sequence:09d}62026-12-01T09:00:00-030002"


def trailer(lines: list[str]) -> str:
    """Tipo 9, com a contagem por tipo das linhas dadas."""
    counts = Counter(line[9:10] for line in lines)
    return "9" * 9 + "".join(f"{counts[kind]:09d}" for kind in "234567") + "9"


def afd(*lines: str, head: str | None = None, signature: str = LITERAL_SIGNATURE) -> str:
    """Um arquivo completo: cabeçalho, linhas, trailer e assinatura."""
    body = [header() if head is None else head, *lines, trailer(list(lines)), signature]
    return "".join(f"{line}\r\n" for line in body)
