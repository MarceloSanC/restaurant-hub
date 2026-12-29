import { parseXml, xmlChild, xmlText } from '@/shared/lib/xml'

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
