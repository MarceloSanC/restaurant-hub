import { errorCode } from '@/shared/api/errors'
import { parseXml, xmlChild, xmlText } from '@/shared/lib/xml'
import { stockErrorMessage } from './messages'

/** Espelho de `MAX_INVOICE_BYTES` do backend: acima disso nem se envia. */
export const MAX_INVOICE_BYTES = 1024 * 1024

/** O arquivo escolhido, já lido: o mesmo conteúdo vai na conferência e na entrada, mesmo que o original mude. */
export interface InvoiceFile {
  /** Só para a chave da consulta: escolher o mesmo arquivo de novo confere de novo. */
  id: string
  name: string
  body: Blob
  root: Element | null
}

export async function readInvoiceFile(file: File): Promise<InvoiceFile> {
  const bytes = await file.arrayBuffer()
  return {
    id: crypto.randomUUID(),
    name: file.name,
    body: new Blob([bytes], { type: 'application/xml' }),
    root: parseXml(bytes)?.documentElement ?? null,
  }
}

export interface Party {
  name: string
  taxId: string
}

/** Para quem a nota foi emitida. O sistema não guarda o CNPJ do restaurante, então quem confere é a pessoa. */
export function recipientOf({ root }: InvoiceFile): Party | null {
  const dest = xmlChild(root, 'NFe/infNFe/dest')
  if (!dest) return null
  return { name: xmlText(dest, 'xNome'), taxId: xmlText(dest, 'CNPJ') || xmlText(dest, 'CPF') }
}

/** `11222333000181` → `11.222.333/0001-81`; o CNPJ novo tem letras. Outro formato fica como veio. */
export function formatTaxId(taxId: string): string {
  if (/^[0-9A-Z]{12}\d{2}$/.test(taxId)) return taxId.replace(/^(.{2})(.{3})(.{3})(.{4})(.{2})$/, 'CNPJ $1.$2.$3/$4-$5')
  if (/^\d{11}$/.test(taxId)) return taxId.replace(/^(.{3})(.{3})(.{3})(.{2})$/, 'CPF $1.$2.$3-$4')
  return taxId
}

const BY_HAND = 'Se a mercadoria entrou, lance pela “Entrada” de cada insumo no Estoque.'
/** `cStat` do protocolo que dizem "cancelada": homologado, e fora do prazo. */
const CANCELLED = ['101', '151', '155']
/** Tipo do evento de cancelamento da NF-e. */
const CANCELLATION_EVENT = '110111'
const PURPOSE: Record<string, string> = { '2': 'complementar', '3': 'de ajuste', '4': 'de devolução' }

/**
 * Por que este XML não dá entrada, em português de quem compra. O backend recusa com um código só e
 * o motivo em jargão fiscal no `detail`; os fatos estão no arquivo, lidos na mesma ordem dele.
 * `null` = nada aqui explica, vale a mensagem do servidor.
 */
function whyNotPurchase(root: Element | null): string | null {
  if (!root) return 'Este arquivo não é um XML. O PDF da nota (DANFE) não serve: peça ao fornecedor o arquivo .xml da NF-e.'
  if (root.localName === 'procEventoNFe') {
    return xmlText(root, 'evento/infEvento/tpEvento') === CANCELLATION_EVENT
      ? 'Este arquivo avisa que a nota foi cancelada; ele não é a nota. Se ela já deu entrada no estoque, estorne-a em Notas de compra.'
      : 'Este arquivo é um aviso sobre a nota, não a nota. Peça ao fornecedor o XML da NF-e.'
  }
  if (root.localName === 'NFe') return 'Este XML está sem a autorização da SEFAZ. Peça ao fornecedor o XML autorizado, o mesmo que ele envia ao contador.'
  if (root.localName !== 'nfeProc') return 'Este XML não é de uma nota de compra (NF-e). Confira se escolheu o arquivo certo.'

  const info = xmlChild(root, 'NFe/infNFe')
  const protocol = xmlChild(root, 'protNFe/infProt')
  if (!info || !protocol) return 'O XML da nota está incompleto. Peça ao fornecedor para enviar de novo.'
  if (xmlText(info, 'ide/mod') === '65') return `Este é um cupom fiscal de consumidor (NFC-e), não uma nota de compra. ${BY_HAND}`
  if (xmlText(info, 'ide/tpAmb') !== '1' || xmlText(protocol, 'tpAmb') !== '1') {
    return 'Esta nota é de teste e não tem valor. Peça ao fornecedor a nota de verdade.'
  }
  const status = xmlText(protocol, 'cStat')
  if (CANCELLED.includes(status)) return 'Esta nota foi cancelada pelo fornecedor e não vale mais. Peça a nota que ficou no lugar dela.'
  if (status !== '100' && status !== '150') return 'A SEFAZ não autorizou esta nota, então ela não vale. Fale com o fornecedor.'
  const purpose = PURPOSE[xmlText(info, 'ide/finNFe')]
  if (purpose) return `Esta nota é ${purpose}, não de compra. ${BY_HAND}`
  if (xmlText(info, 'ide/tpNF') !== '1') return `Esta é uma nota de entrada emitida por quem recebeu, não uma venda do fornecedor. ${BY_HAND}`
  return null
}

export const TOO_LARGE = 'O arquivo passa de 1 MB, e o XML de uma nota não chega a isso. Confira se escolheu o arquivo certo.'

export function invoiceRefusal(error: unknown, file: InvoiceFile): string {
  const code = errorCode(error)
  if (code === 'invoice_too_large') return TOO_LARGE
  if (code === 'unreadable_invoice' || code === 'invoice_not_accepted' || code === 'invalid_invoice') {
    return whyNotPurchase(file.root) ?? stockErrorMessage(error)
  }
  return stockErrorMessage(error)
}
