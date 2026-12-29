import { describe, expect, it } from 'vitest'
import { nfeXml } from '@/test/nfe'
import { formatTaxId, readInvoiceFile, recipientOf } from './invoice-file'

const read = (content: string) => readInvoiceFile(new File([content], 'nota.xml'))

describe('leitura do arquivo', () => {
  it('traz o destinatário e guarda o conteúdo como veio, na codificação declarada', async () => {
    const xml = nfeXml([{}], { recipient: 'Cantina São João', encoding: 'ISO-8859-1' })
    const latin = Uint8Array.from(xml, (c) => c.charCodeAt(0))
    const file = await readInvoiceFile(new File([latin], 'nota.xml', { type: 'text/plain' }))
    expect(recipientOf(file)).toEqual({ name: 'Cantina São João', taxId: '99888777000166' })
    expect(file.body.type).toBe('application/xml')
    expect(new Uint8Array(await file.body.arrayBuffer())).toEqual(latin)
    expect(recipientOf(await read('<nfeProc/>'))).toBeNull()
  })

  it('formata CNPJ (inclusive com letras) e CPF', () => {
    expect(formatTaxId('11222333000181')).toBe('CNPJ 11.222.333/0001-81')
    expect(formatTaxId('12ABC34501DE35')).toBe('CNPJ 12.ABC.345/01DE-35')
    expect(formatTaxId('12345678909')).toBe('CPF 123.456.789-09')
    expect(formatTaxId('')).toBe('')
  })
})
