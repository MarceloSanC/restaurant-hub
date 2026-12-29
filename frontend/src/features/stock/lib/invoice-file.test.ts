import { describe, expect, it } from 'vitest'
import { ApiError } from '@/shared/api/errors'
import { nfeXml, type NfeOptions } from '@/test/nfe'
import { formatTaxId, invoiceRefusal, readInvoiceFile, recipientOf } from './invoice-file'

const read = (content: string) => readInvoiceFile(new File([content], 'nota.xml'))
const refused = (code = 'invoice_not_accepted') =>
  new ApiError({ status: 422, type: 'inventory_error', detail: 'o motivo do servidor', payload: { code } })
const why = async (content: string, code?: string) => invoiceRefusal(refused(code), await read(content))
const event = (type: string) => `<procEventoNFe><evento><infEvento><tpEvento>${type}</tpEvento></infEvento></evento></procEventoNFe>`

describe('invoiceRefusal', () => {
  it.each<[string, NfeOptions, RegExp]>([
    ['cancelada', { status: '101' }, /foi cancelada pelo fornecedor/],
    ['cancelada fora do prazo', { status: '155' }, /foi cancelada pelo fornecedor/],
    ['não autorizada', { status: '110' }, /SEFAZ não autorizou/],
    ['cupom', { model: '65' }, /cupom fiscal de consumidor/],
    ['de teste', { environment: '2' }, /é de teste/],
    ['devolução', { purpose: '4' }, /é de devolução, não de compra/],
    ['complementar', { purpose: '2' }, /é complementar, não de compra/],
    ['entrada', { operation: '0' }, /nota de entrada emitida por quem recebeu/],
  ])('nota %s', async (_, options, expected) => {
    expect(await why(nfeXml([{}], options))).toMatch(expected)
  })

  it.each([
    ['PDF', '%PDF-1.7 …', /PDF da nota \(DANFE\) não serve/],
    ['aviso de cancelamento', event('110111'), /avisa que a nota foi cancelada/],
    ['carta de correção', event('110110'), /é um aviso sobre a nota/],
    ['nota sem protocolo', '<NFe><infNFe/></NFe>', /sem a autorização da SEFAZ/],
    ['outro XML', '<cteProc/>', /não é de uma nota de compra/],
    ['nota pela metade', '<nfeProc><NFe/></nfeProc>', /está incompleto/],
  ])('arquivo que não é a nota: %s', async (_, content, expected) => {
    expect(await why(content, 'unreadable_invoice')).toMatch(expected)
  })

  it('o que o arquivo não explica fica com a mensagem do servidor', async () => {
    expect(await why(nfeXml(), 'invalid_invoice')).toBe('O motivo do servidor')
    expect(invoiceRefusal(refused('invoice_too_large'), await read(''))).toMatch(/passa de 1 MB/)
  })
})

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
