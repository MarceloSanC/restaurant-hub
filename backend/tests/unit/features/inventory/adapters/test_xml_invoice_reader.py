"""As leis L-IR1 a L-IR4 do leitor da NF-e, com arquivos fictícios."""

import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Final

import pytest

from restaurant_hub.features.inventory.adapters.out.nfe.xml_invoice_reader import XmlInvoiceReader
from restaurant_hub.features.inventory.application.errors import (
    InvoiceNotAcceptedError,
    InvoiceRefusal,
    InvoiceTooLargeError,
    UnreadableInvoiceError,
)
from restaurant_hub.features.inventory.application.ports.out.invoice_reader import (
    MAX_INVOICE_BYTES,
    InvoiceReader,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidInvoiceError
from restaurant_hub.features.inventory.domain.value_objects.invoice import (
    AccessKey,
    InvoiceItem,
    PurchaseInvoice,
    Supplier,
    SupplierItem,
)
from tests.fakes.features.inventory.nfe_builder import (
    OTHER_SUPPLIER,
    SUPPLIER,
    Line,
    access_key,
    nfe,
)

pytestmark = pytest.mark.unit

_READER: InvoiceReader = XmlInvoiceReader()


def _read(xml: str) -> PurchaseInvoice:
    return _READER.read(xml.encode())


def test_a_nota_lida_por_inteiro() -> None:
    lida = _read(nfe(Line(), Line("FAR 5", "FARINHA & CIA", "SC", "1.5", "99.9".ljust(5, "0"))))

    assert lida == PurchaseInvoice(
        access_key=AccessKey(access_key()),
        supplier=Supplier(SUPPLIER, "Hortifruti Fictício Ltda"),
        issued_at=datetime(2026, 12, 27, 11, 30, tzinfo=UTC),
        items=(
            InvoiceItem(
                1,
                SupplierItem(SUPPLIER, "TOM-01", "CX"),
                "TOMATE ITALIANO CX 20KG",
                Decimal("2.0000"),
                Decimal("180.00"),
            ),
            InvoiceItem(
                2,
                SupplierItem(SUPPLIER, "FAR 5", "SC"),
                "FARINHA & CIA",
                Decimal("1.5"),
                Decimal("99.90"),
            ),
        ),
    )
    assert (lida.access_key.series, lida.access_key.number) == (1, 1234)


def test_l_ir3_a_quantidade_e_o_texto_da_nota_e_nao_um_float() -> None:
    lida = _read(nfe(Line(quantity="99999999999.9999", total="9999999999999.99")))

    assert str(lida.items[0].quantity) == "99999999999.9999"
    assert str(lida.items[0].total) == "9999999999999.99"


@pytest.mark.parametrize("documento", [OTHER_SUPPLIER, "12345678909"])
def test_fornecedor_com_cnpj_alfanumerico_ou_cpf(documento: str) -> None:
    lida = _read(nfe(tax_id=documento))

    assert lida.supplier.tax_id == documento
    assert documento in lida.access_key.value


def test_l_ir4_campo_que_o_leiaute_ganhar_e_ignorado() -> None:
    xml = nfe().replace("<indTot>", "<campoNovo><x>1</x></campoNovo><indTot>")

    assert _read(xml) == _read(nfe())


def test_autorizacao_fora_de_prazo_tambem_vale() -> None:
    assert _read(nfe().replace("<cStat>100<", "<cStat>150<")) == _read(nfe())


# ---- L-IR1: o arquivo é hostil --------------------------------------------------------------

_LACO = "".join(
    f'<!ENTITY e{i} "{f"&e{i - 1};" * 10}">' if i else '<!ENTITY e0 "ha">' for i in range(10)
)
_PROLOGOS_HOSTIS = {
    "expansao de entidades": f"<!DOCTYPE x [{_LACO}]>",
    "expansao quadratica": f'<!DOCTYPE x [<!ENTITY e9 "{"a" * 50_000}">]>',
    "arquivo local": '<!DOCTYPE x [<!ENTITY e9 SYSTEM "file:///etc/passwd">]>',
    "rede": '<!DOCTYPE x [<!ENTITY e9 SYSTEM "http://127.0.0.1:1/x">]>',
    "entidade de parametro": '<!DOCTYPE x [<!ENTITY % p SYSTEM "http://127.0.0.1:1/x"> %p;]>',
    "dtd externa": '<!DOCTYPE x SYSTEM "http://127.0.0.1:1/x.dtd">',
    "dtd vazia": "<!DOCTYPE nfeProc>",
}


@pytest.mark.parametrize("prologo", _PROLOGOS_HOSTIS.values(), ids=_PROLOGOS_HOSTIS.keys())
def test_l_ir1_doctype_e_recusado_antes_de_qualquer_expansao(prologo: str) -> None:
    usa = "&e9;" if "e9" in prologo else "x"
    xml = nfe(prolog=prologo).replace("TOMATE ITALIANO CX 20KG", usa)
    inicio = time.perf_counter()

    with pytest.raises(UnreadableInvoiceError, match="DOCTYPE"):
        _read(xml)

    assert time.perf_counter() - inicio < 1


def test_l_ir1_o_tamanho_e_conferido_antes_do_parser() -> None:
    nota = nfe().encode()
    no_limite = nota + b" " * (MAX_INVOICE_BYTES - len(nota))

    assert _READER.read(no_limite) == _READER.read(nota)
    with pytest.raises(InvoiceTooLargeError):
        _READER.read(no_limite + b" ")
    with pytest.raises(InvoiceTooLargeError):
        _READER.read(b"<!DOCTYPE x>" * MAX_INVOICE_BYTES)


@pytest.mark.parametrize(
    "conteudo",
    [
        b"",
        b"nota",
        b"\x00\xff\xfe",
        b"%PDF-1.7",
        b"PK\x03\x04",
        b"<nfeProc>",
        b"<a>&naoexiste;</a>",
        b'<?xml version="1.0" encoding="nao-existe"?><a/>',
        b'<?xml version="1.0" encoding="utf-7"?><a/>',
        b'<?xml version="1.0" encoding="shift_jis"?><a/>',
        b"<a/>",
        b'<nfeProc xmlns="urn:outro"/>',
        b'<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe"/>',
        b"<a>" * 100_000 + b"</a>" * 100_000,
        b"<a " + b" ".join(b'a%d="1"' % i for i in range(50_000)) + b"/>",
    ],
    ids=lambda c: repr(c[:24]),
)
def test_l_ir1_lixo_e_recusado_com_o_erro_declarado(conteudo: bytes) -> None:
    with pytest.raises(UnreadableInvoiceError):
        _READER.read(conteudo)


def test_a_nota_sem_o_protocolo_da_sefaz_nao_serve() -> None:
    xml = nfe()
    so_a_nota = xml[xml.index("<NFe>") : xml.index("<protNFe")].replace(
        "<NFe>", '<NFe xmlns="http://www.portalfiscal.inf.br/nfe">'
    )

    with pytest.raises(UnreadableInvoiceError, match="nfeProc"):
        _read(so_a_nota)


# ---- L-IR2: só nota que dá entrada ----------------------------------------------------------


_NORMAL = "<finNFe>1<"
_RECUSAS: Final = [
    ('<infNFe versao="4.00"', '<infNFe versao="3.10"', "unsupported_layout", "leiaute"),
    ("<mod>55<", "<mod>65<", "consumer_receipt", "modelo 55"),
    ("<mod>55<", "<mod>57<", "other_document", "modelo 55"),
    ("<tpAmb>1</tpAmb><finNFe>", "<tpAmb>2</tpAmb><finNFe>", "test_environment", "teste"),
    ("<infProt><tpAmb>1<", "<infProt><tpAmb>2<", "test_environment", "teste"),
    *(("<cStat>100<", f"<cStat>{c}<", "canceled", "cancelada") for c in ("101", "151", "155")),
    ("<cStat>100<", "<cStat>110<", "not_authorized", "SEFAZ não autorizou"),
    ("<tpNF>1<", "<tpNF>0<", "inbound", "venda normal"),
    (_NORMAL, "<finNFe>2<", "complement", "venda normal"),
    (_NORMAL, "<finNFe>3<", "adjustment", "venda normal"),
    (_NORMAL, "<finNFe>4<", "return", "venda normal"),
    (_NORMAL, "<finNFe>5<", "other_purpose", "venda normal"),
    (_NORMAL, "<finNFe>6<", "other_purpose", "venda normal"),
]


@pytest.mark.parametrize(("de", "para", "motivo", "frase"), _RECUSAS)
def test_l_ir2_nota_que_nao_e_compra_e_recusada_com_o_motivo(
    de: str, para: str, motivo: str, frase: str
) -> None:
    xml = nfe()
    assert xml.count(de) == 1

    with pytest.raises(InvoiceNotAcceptedError, match=frase) as excinfo:
        _read(xml.replace(de, para))

    assert excinfo.value.reason == motivo


def test_todo_motivo_de_recusa_tem_a_sua_nota() -> None:
    assert {motivo for _, _, motivo, _ in _RECUSAS} == set(InvoiceRefusal)


def test_a_devolucao_que_e_nota_de_entrada_e_devolucao() -> None:
    xml = nfe().replace("<tpNF>1<", "<tpNF>0<").replace(_NORMAL, "<finNFe>4<")

    with pytest.raises(InvoiceNotAcceptedError) as excinfo:
        _read(xml)

    assert excinfo.value.reason is InvoiceRefusal.RETURN


@pytest.mark.parametrize(
    ("de", "para"),
    [
        ("<cProd>TOM-01</cProd>", ""),
        ("<uCom>CX</uCom>", ""),
        ("<cStat>100</cStat>", ""),
        ("<dhEmi>2026-12-27T", "<dhEmi>2026-13-27T"),
        ("08:30:00-03:00", "08:30:00"),
        ('nItem="1"', 'nItem="0"'),
        ('nItem="1"', ""),
        *(("<qCom>2.0000<", f"<qCom>{q}<") for q in ("", "-1", "1e3", "NaN", "2,5", "1.23456")),
        *(("<qCom>2.0000<", f"<qCom>{q}<") for q in ("\u0661", "1" * 12)),
        ("<vProd>180.00</vProd><cEANTrib>", "<vProd>18O</vProd><cEANTrib>"),
        (f"<chNFe>{access_key()}", f"<chNFe>{access_key(9)}"),
    ],
)
def test_campo_ausente_ou_fora_do_tipo_e_nota_ilegivel(de: str, para: str) -> None:
    xml = nfe()
    assert xml.count(de) == 1, de

    with pytest.raises(UnreadableInvoiceError):
        _read(xml.replace(de, para))


@pytest.mark.parametrize(
    ("de", "para"),
    [
        (access_key(), "NFe123"),
        (access_key(), access_key(model="65")),
        (SUPPLIER + "</CNPJ>", "123</CNPJ>"),
        ("<cProd>TOM-01<", f"<cProd>{'A' * 61}<"),
        ("<cProd>TOM-01<", "<cProd> <"),
        ("<uCom>CX<", "<uCom>CAIXOTE<"),
        ("<qCom>2.0000<", "<qCom>0.0000<"),
        ("Hortifruti Fictício Ltda", "H" * 61),
        ("TOMATE ITALIANO CX 20KG", "T" * 121),
        ('nItem="2"', 'nItem="1"'),
        ('nItem="2"', 'nItem="991"'),
    ],
)
def test_dado_fora_do_que_a_nfe_admite_e_nota_invalida(de: str, para: str) -> None:
    xml = nfe(Line(), Line("OUTRO", "OUTRO", "KG"))
    assert de in xml

    with pytest.raises(InvalidInvoiceError):
        _read(xml.replace(de, para))
