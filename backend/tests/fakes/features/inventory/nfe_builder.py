"""XML de NF-e fictício, na forma do leiaute 4.00: nenhum dado de nota real entra no repositório.

CNPJ, nomes e números são inventados. O que o leitor não usa (imposto, transporte, assinatura)
aparece em amostra, porque a nota de verdade o traz.
"""

from dataclasses import dataclass
from xml.sax.saxutils import escape

SUPPLIER = "11222333000181"
OTHER_SUPPLIER = "12ABC34501DE35"  # CNPJ alfanumérico


def access_key(number: int = 1234, *, tax_id: str = SUPPLIER, model: str = "55") -> str:
    """Chave de 44 posições: UF 35, dezembro de 2026, série 1; o dígito final é inventado."""
    return f"352612{tax_id:0>14}{model}001{number:09d}1{number % 10**8:08d}7"


@dataclass(frozen=True)
class Line:
    """Um item da nota fictícia."""

    code: str = "TOM-01"
    description: str = "TOMATE ITALIANO CX 20KG"
    unit: str = "CX"
    quantity: str = "2.0000"
    total: str = "180.00"

    def render(self, number: int) -> str:
        return (
            f'<det nItem="{number}"><prod><cProd>{escape(self.code)}</cProd>'
            f"<cEAN>SEM GTIN</cEAN><xProd>{escape(self.description)}</xProd><NCM>07020000</NCM>"
            f"<CFOP>5102</CFOP><uCom>{escape(self.unit)}</uCom><qCom>{self.quantity}</qCom>"
            f"<vUnCom>90.0000000000</vUnCom><vProd>{self.total}</vProd>"
            "<cEANTrib>SEM GTIN</cEANTrib><uTrib>KG</uTrib><qTrib>40.0000</qTrib>"
            "<vUnTrib>4.5000000000</vUnTrib><indTot>1</indTot></prod>"
            "<imposto><vTotTrib>0.00</vTotTrib></imposto></det>"
        )


def nfe(
    *lines: Line,
    number: int = 1234,
    tax_id: str = SUPPLIER,
    supplier: str = "Hortifruti Fictício Ltda",
    issued_at: str = "2026-12-27T08:30:00-03:00",
    prolog: str = '<?xml version="1.0" encoding="UTF-8"?>',
) -> str:
    """O arquivo de distribuição (`nfeProc`) de uma nota autorizada."""
    key = access_key(number, tax_id=tax_id)
    document = "CPF" if len(tax_id) == 11 else "CNPJ"  # noqa: PLR2004
    items = "".join(line.render(i) for i, line in enumerate(lines or (Line(),), start=1))
    return (
        f'{prolog}<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe" versao="4.00">'
        f'<NFe><infNFe versao="4.00" Id="NFe{key}"><ide><cUF>35</cUF>'
        f"<cNF>{number % 10**8:08d}</cNF>"
        "<natOp>Venda de mercadoria</natOp><mod>55</mod><serie>1</serie>"
        f"<nNF>{number}</nNF><dhEmi>{issued_at}</dhEmi><tpNF>1</tpNF><idDest>1</idDest>"
        "<tpAmb>1</tpAmb><finNFe>1</finNFe></ide>"
        f"<emit><{document}>{tax_id}</{document}><xNome>{escape(supplier)}</xNome></emit>"
        "<dest><CNPJ>44555666000181</CNPJ><xNome>Cantina Fictícia</xNome></dest>"
        f"{items}<total><ICMSTot><vProd>180.00</vProd></ICMSTot></total></infNFe>"
        '<Signature xmlns="http://www.w3.org/2000/09/xmldsig#"><SignatureValue>x'
        "</SignatureValue></Signature></NFe>"
        f'<protNFe versao="4.00"><infProt><tpAmb>1</tpAmb><chNFe>{key}</chNFe>'
        "<dhRecbto>2026-12-27T08:31:00-03:00</dhRecbto><cStat>100</cStat>"
        "<xMotivo>Autorizado o uso da NF-e</xMotivo></infProt></protNFe></nfeProc>"
    )
