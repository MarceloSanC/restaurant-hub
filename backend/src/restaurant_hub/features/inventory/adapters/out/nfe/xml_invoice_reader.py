"""Adapter de `InvoiceReader`: o XML da NF-e, leiaute 4.00 (ADR 9.3.0001).

O arquivo que o fornecedor entrega é o de distribuição, `nfeProc`: a nota (`NFe`) e o protocolo
da SEFAZ (`protNFe`). Os caminhos daqui foram conferidos no pacote de schemas `PL_010i_v1.03`.

O parser é o do `defusedxml` com `forbid_dtd=True`: a NF-e não usa `DOCTYPE`, e sem ele não há
entidade para expandir nem referência externa para buscar.
"""

import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Final
from xml.etree.ElementTree import Element, ParseError

from defusedxml import ElementTree as SafeElementTree
from defusedxml.common import DefusedXmlException

from restaurant_hub.features.inventory.application.errors import (
    InvoiceNotAcceptedError,
    InvoiceRefusal,
    InvoiceTooLargeError,
    UnreadableInvoiceError,
)
from restaurant_hub.features.inventory.application.ports.out.invoice_reader import (
    MAX_INVOICE_BYTES,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice import (
    AccessKey,
    InvoiceItem,
    PurchaseInvoice,
    Supplier,
    SupplierItem,
)

_NAMESPACE: Final = "http://www.portalfiscal.inf.br/nfe"
_PREFIXES: Final = {"n": _NAMESPACE}
_ROOT_TAG: Final = f"{{{_NAMESPACE}}}nfeProc"
_ID_PREFIX: Final = "NFe"

# Autorizado, e autorizado fora de prazo (MOC 7.0, Anexo I, tabela de `cStat`).
_AUTHORIZED: Final = frozenset({"100", "150"})
# Cancelamento homologado, no prazo e fora dele; os mesmos três que a tela lê. Fontes de terceiros:
# a tabela oficial não foi conferida, e um código a menos aqui só troca o motivo da recusa.
_CANCELED: Final = frozenset({"101", "151", "155"})
_PRODUCTION: Final = "1"
_OUTBOUND: Final = "1"
_NORMAL_PURPOSE: Final = "1"
_OTHER_PURPOSES: Final = {
    "2": InvoiceRefusal.COMPLEMENT,
    "3": InvoiceRefusal.ADJUSTMENT,
    "4": InvoiceRefusal.RETURN,
}
# A NFC-e, o cupom do consumidor.
_OTHER_MODELS: Final = {"65": InvoiceRefusal.CONSUMER_RECEIPT}

# Os tipos `TDec_1104v`, `TDec_1302` e `TDateTimeUTC` do schema, sem o que o domínio já confere.
_QUANTITY: Final = re.compile(r"[0-9]{1,11}(\.[0-9]{1,4})?")
_MONEY: Final = re.compile(r"[0-9]{1,13}(\.[0-9]{2})?")
_INSTANT: Final = re.compile(
    r"20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[+-][0-9]{2}:[0-9]{2}"
)
_ITEM_NUMBER: Final = re.compile(r"[1-9][0-9]{0,2}")


class XmlInvoiceReader:
    """Implementação do port `InvoiceReader` sobre o XML da NF-e."""

    def read(self, content: bytes) -> PurchaseInvoice:
        """L-IR1 a L-IR4."""
        if len(content) > MAX_INVOICE_BYTES:
            raise InvoiceTooLargeError(MAX_INVOICE_BYTES)
        root = _parse(content)
        if root.tag != _ROOT_TAG:
            raise UnreadableInvoiceError(
                "envie o XML da NF-e autorizada, o que o fornecedor manda (nfeProc)"
            )
        info = _child(root, "n:NFe/n:infNFe")
        protocol = _child(root, "n:protNFe/n:infProt")
        _refuse_what_is_not_a_purchase(info, protocol)
        supplier = _supplier(_child(info, "n:emit"))
        return PurchaseInvoice(
            access_key=_access_key(info, protocol),
            supplier=supplier,
            issued_at=_instant(_text(info, "n:ide/n:dhEmi")),
            items=tuple(_item(det, supplier) for det in info.iterfind("n:det", _PREFIXES)),
        )


def _parse(content: bytes) -> Element:
    try:
        root: Element = SafeElementTree.fromstring(content, forbid_dtd=True)
    except DefusedXmlException as error:
        raise UnreadableInvoiceError("o arquivo traz DOCTYPE ou entidade, proibidos") from error
    except (ParseError, ValueError, LookupError) as error:
        # `ValueError` e `LookupError`: codificação declarada que o `expat` não lê.
        raise UnreadableInvoiceError("o arquivo não é um XML válido") from error
    return root


def _child(parent: Element, path: str) -> Element:
    found = parent.find(path, _PREFIXES)
    if found is None:
        raise UnreadableInvoiceError(f"falta o campo {path.replace('n:', '')}")
    return found


def _text(parent: Element, path: str) -> str:
    return (_child(parent, path).text or "").strip()


def _refuse_what_is_not_a_purchase(info: Element, protocol: Element) -> None:
    """L-IR2."""
    if info.get("versao") != "4.00":
        raise InvoiceNotAcceptedError(
            InvoiceRefusal.UNSUPPORTED_LAYOUT, "só o leiaute 4.00 da NF-e é lido"
        )
    model = _text(info, "n:ide/n:mod")
    if model != "55":
        raise InvoiceNotAcceptedError(
            _OTHER_MODELS.get(model, InvoiceRefusal.OTHER_DOCUMENT),
            "não é uma NF-e modelo 55 (cupom fiscal não serve)",
        )
    if {_text(info, "n:ide/n:tpAmb"), _text(protocol, "n:tpAmb")} != {_PRODUCTION}:
        raise InvoiceNotAcceptedError(
            InvoiceRefusal.TEST_ENVIRONMENT, "foi emitida em ambiente de teste, sem valor fiscal"
        )
    status = _text(protocol, "n:cStat")
    if status in _CANCELED:
        raise InvoiceNotAcceptedError(InvoiceRefusal.CANCELED, "ela consta como cancelada na SEFAZ")
    if status not in _AUTHORIZED:
        raise InvoiceNotAcceptedError(
            InvoiceRefusal.NOT_AUTHORIZED, "a SEFAZ não autorizou o uso dela"
        )
    # A finalidade antes do sentido: a devolução costuma ser também nota de entrada.
    purpose, direction = _text(info, "n:ide/n:finNFe"), _text(info, "n:ide/n:tpNF")
    if purpose != _NORMAL_PURPOSE or direction != _OUTBOUND:
        raise InvoiceNotAcceptedError(
            InvoiceRefusal.INBOUND
            if purpose == _NORMAL_PURPOSE
            else _OTHER_PURPOSES.get(purpose, InvoiceRefusal.OTHER_PURPOSE),
            "só nota de venda normal do fornecedor; devolução, ajuste, complemento e nota de "
            "entrada se lançam à mão",
        )


def _access_key(info: Element, protocol: Element) -> AccessKey:
    """A chave da nota, que tem de ser a que a SEFAZ autorizou."""
    key = info.get("Id", "").removeprefix(_ID_PREFIX)
    if key != _text(protocol, "n:chNFe"):
        raise UnreadableInvoiceError("a chave da nota não é a do protocolo de autorização")
    return AccessKey(key)


def _supplier(emit: Element) -> Supplier:
    document = "n:CPF" if emit.find("n:CNPJ", _PREFIXES) is None else "n:CNPJ"
    return Supplier(tax_id=_text(emit, document), name=_text(emit, "n:xNome"))


def _item(det: Element, supplier: Supplier) -> InvoiceItem:
    number = det.get("nItem", "")
    if _ITEM_NUMBER.fullmatch(number) is None:
        raise UnreadableInvoiceError("item sem número válido")
    product = _child(det, "n:prod")
    return InvoiceItem(
        number=int(number),
        supplier_item=SupplierItem(
            supplier_tax_id=supplier.tax_id,
            code=_text(product, "n:cProd"),
            unit=_text(product, "n:uCom"),
        ),
        description=_text(product, "n:xProd"),
        quantity=_decimal(_text(product, "n:qCom"), _QUANTITY, f"quantidade do item {number}"),
        total=_decimal(_text(product, "n:vProd"), _MONEY, f"valor do item {number}"),
    )


def _decimal(raw: str, pattern: re.Pattern[str], field: str) -> Decimal:
    """L-IR3."""
    if pattern.fullmatch(raw) is None:
        raise UnreadableInvoiceError(f"{field} não é um número da NF-e")
    return Decimal(raw)


def _instant(raw: str) -> datetime:
    if _INSTANT.fullmatch(raw) is not None:
        try:
            return datetime.fromisoformat(raw).astimezone(UTC)
        except ValueError:
            pass
    raise UnreadableInvoiceError("a data de emissão não é válida")
