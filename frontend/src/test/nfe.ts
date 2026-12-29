/**
 * XML de NF-e FICTÍCIO, na forma do leiaute 4.00, para os testes e para o `smoke:live` (que o importa
 * direto no Node: só sintaxe apagável aqui). CNPJ, nomes e números são inventados; o repositório é
 * público, e nenhuma nota de verdade entra nele. Espelho do `nfe_builder.py` do backend.
 */
export interface NfeLine {
  code?: string
  description?: string
  unit?: string
  quantity?: string
  total?: string
}

export interface NfeOptions {
  number?: number
  supplierTaxId?: string
  supplier?: string
  recipientTaxId?: string
  recipient?: string
  /** Modelo: 55 é a nota, 65 o cupom. */
  model?: string
  /** 1 produção, 2 teste. */
  environment?: string
  /** 100 autorizada, 101 cancelada. */
  status?: string
  /** 1 saída do fornecedor, 0 entrada. */
  operation?: string
  /** 1 normal, 4 devolução. */
  purpose?: string
  encoding?: string
}

const escape = (text: string) => text.replaceAll('&', '&amp;').replaceAll('<', '&lt;')

export function nfeXml(lines: NfeLine[] = [{}], options: NfeOptions = {}): string {
  const {
    number = 1234,
    supplierTaxId = '11222333000181',
    supplier = 'Hortifruti Fictício Ltda',
    recipientTaxId = '99888777000166',
    recipient = 'Cantina Fictícia',
    model = '55',
    environment = '1',
    status = '100',
    operation = '1',
    purpose = '1',
    encoding = 'UTF-8',
  } = options
  const key = `352612${supplierTaxId}${model}001${String(number).padStart(9, '0')}1${String(number).padStart(8, '0')}7`
  const items = lines
    .map(
      ({ code = 'TOM-01', description = 'TOMATE ITALIANO CX 20KG', unit = 'CX', quantity = '2.0000', total = '180.00' }, i) =>
        `<det nItem="${i + 1}"><prod><cProd>${escape(code)}</cProd><xProd>${escape(description)}</xProd><NCM>07020000</NCM>` +
        `<uCom>${escape(unit)}</uCom><qCom>${quantity}</qCom><vProd>${total}</vProd></prod></det>`,
    )
    .join('')
  return (
    `<?xml version="1.0" encoding="${encoding}"?><nfeProc xmlns="http://www.portalfiscal.inf.br/nfe" versao="4.00">` +
    `<NFe><infNFe versao="4.00" Id="NFe${key}"><ide><mod>${model}</mod><serie>1</serie><nNF>${number}</nNF>` +
    `<dhEmi>2026-12-27T08:30:00-03:00</dhEmi><tpNF>${operation}</tpNF><tpAmb>${environment}</tpAmb><finNFe>${purpose}</finNFe></ide>` +
    `<emit><CNPJ>${supplierTaxId}</CNPJ><xNome>${escape(supplier)}</xNome></emit>` +
    `<dest><CNPJ>${recipientTaxId}</CNPJ><xNome>${escape(recipient)}</xNome></dest>${items}</infNFe></NFe>` +
    `<protNFe versao="4.00"><infProt><tpAmb>${environment}</tpAmb><chNFe>${key}</chNFe><cStat>${status}</cStat></infProt></protNFe></nfeProc>`
  )
}
