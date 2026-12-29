import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { InvoicePreview, NotStockMark, ReceivedInvoice, StockEntry, StockItem, SupplierItemLink } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { apiFailure, connectStoredSessionAuth } from '@/test/helpers'
import { nfeXml, type NfeOptions } from '@/test/nfe'
import { IDS, installMock, loginAs } from '@/test/render'

/** inventory — nota de compra contra o contrato das Stages 9.3 e 9.4 do backend. */
const TOMATO = '12000000-0000-4000-8000-000000000001'
const OREGANO = '12000000-0000-4000-8000-000000000005'
const unitPath = (unit = IDS.centro) => `/units/${unit}`
const xml = (content: string) => new Blob([content], { type: 'application/xml' })
const preview = (content: string, unit?: string) => apiFetch<InvoicePreview>(`${unitPath(unit)}/invoices/preview`, { method: 'POST', body: xml(content) })
const receive = (content: string, unit?: string) => apiFetch<ReceivedInvoice>(`${unitPath(unit)}/invoices`, { method: 'POST', body: xml(content) })
const list = (query = {}) => apiFetch<ReceivedInvoice[]>(`${unitPath()}/invoices`, { query })
const reverse = (id: string) => apiFetch<ReceivedInvoice>(`${unitPath()}/invoices/${id}/reversals`, { method: 'POST', body: {} })
const link = (factor: string, ingredient_id = TOMATO) =>
  apiFetch<SupplierItemLink>(`${unitPath()}/supplier-items`, {
    method: 'PUT',
    body: { supplier_tax_id: '11222333000181', item_code: 'TOM-01', item_unit: 'CX', ingredient_id, factor },
  })
const balance = async (id: string) => (await apiFetch<StockItem[]>(`${unitPath()}/stock`)).find((i) => i.ingredient_id === id)?.balance
const entries = (id: string) => apiFetch<StockEntry[]>(`${unitPath()}/stock/${id}/entries`)
const failure = async (promise: Promise<unknown>) => {
  const { status, payload } = await apiFailure(promise)
  return { ...(payload as Record<string, unknown>), status }
}

beforeEach(async () => {
  installMock()
  connectStoredSessionAuth()
  await loginAs('manager')
})
afterEach(() => {
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('nota de compra', () => {
  it('prévia não grava; ligada uma vez, a próxima nota do fornecedor já vem convertida', async () => {
    expect(await preview(nfeXml())).toMatchObject({
      number: 1234,
      series: 1,
      supplier_name: 'Hortifruti Fictício Ltda',
      issued_at: '2026-12-27T11:30:00.000Z',
      already_received: false,
      items: [{ item_number: 1, item_code: 'TOM-01', item_unit: 'CX', sold_quantity: '2.0000', ingredient: null, factor: null, quantity: null, pending: true }],
    })
    expect(await link('20')).toMatchObject({ factor: '20.000000', ingredient: { ingredient_id: TOMATO } })
    expect((await preview(nfeXml([{ quantity: '3.0000' }], { number: 1235 }))).items[0]).toMatchObject({ quantity: '60.000', pending: false })
    expect(await balance(TOMATO)).toBe('22.500')
  })

  it('entra inteira, uma vez no restaurante, e sai inteira pelo estorno; estornada, entra de novo', async () => {
    expect(await failure(receive(nfeXml()))).toMatchObject({ status: 409, code: 'invoice_items_pending' })
    await link('20')
    const invoice = await receive(nfeXml())
    expect(await balance(TOMATO)).toBe('62.500')
    expect((await entries(TOMATO))[0]).toMatchObject({ kind: 'invoice', delta: '40.000', invoice_id: invoice.invoice_id })
    expect((await list())[0]).toMatchObject({ invoice_id: invoice.invoice_id, received_by: IDS.users.manager, received_by_name: 'Rafael Torres', reversed_at: null, reversed_by_name: null })

    await loginAs('owner')
    for (const unit of [IDS.centro, IDS.shopping]) {
      expect(await preview(nfeXml(), unit)).toMatchObject({ already_received: true })
      expect(await failure(receive(nfeXml(), unit))).toMatchObject({ status: 409, code: 'invoice_already_received' })
    }
    const alone = apiFetch(`${unitPath()}/stock/${TOMATO}/reversals`, { method: 'POST', body: { entry_number: 5 } })
    expect(await failure(alone)).toMatchObject({ status: 409, code: 'entry_belongs_to_invoice' })

    expect(await reverse(invoice.invoice_id)).toMatchObject({ reversed_by: IDS.users.owner })
    expect((await list())[0]).toMatchObject({ received_by_name: 'Rafael Torres', reversed_by_name: 'Sílvio Barros' })
    expect(await balance(TOMATO)).toBe('22.500')
    expect(await failure(reverse(invoice.invoice_id))).toMatchObject({ status: 409, code: 'invoice_already_reversed' })
    await receive(nfeXml())
    expect(await balance(TOMATO)).toBe('62.500')
  })

  it('item marcado como fora do estoque fica na nota e não lança; ligação e marca se substituem', async () => {
    const mark = (not_stock: unknown, extra = {}) =>
      apiFetch<NotStockMark>(`${unitPath()}/supplier-items/not-stock`, {
        method: 'PUT',
        body: { supplier_tax_id: '11222333000181', item_code: 'TOM-01', item_unit: 'CX', not_stock, ...extra },
      })
    const item = async () => (await preview(nfeXml())).items[0]
    await link('20')
    expect(await mark(true)).toEqual({ supplier_tax_id: '11222333000181', item_code: 'TOM-01', item_unit: 'CX', not_stock: true })
    expect(await item()).toMatchObject({ not_stock: true, pending: false, ingredient: null, factor: null, quantity: null })
    const invoice = await receive(nfeXml())
    expect(invoice.not_stock_items).toMatchObject([{ item_number: 1, item_code: 'TOM-01', sold_quantity: '2.0000' }])
    expect(await balance(TOMATO)).toBe('22.500')
    expect((await reverse(invoice.invoice_id)).not_stock_items).toEqual(invoice.not_stock_items)

    await mark(false)
    expect(await item()).toMatchObject({ not_stock: false, pending: true })
    await mark(true)
    await link('20')
    await mark(false)
    expect(await item()).toMatchObject({ not_stock: false, pending: false, quantity: '40.000' })
    for (const bad of [mark('true'), mark(true, { ingredient_id: TOMATO })]) expect(await failure(bad)).toMatchObject({ status: 422 })
  })

  it('contada depois da entrada, não se estorna', async () => {
    const [mill] = await list()
    expect(mill).toMatchObject({ supplier_name: 'Moinho Fictício Ltda', number: 987 })
    expect(await failure(reverse(mill?.invoice_id ?? ''))).toMatchObject({ status: 409, code: 'invoice_precedes_count' })
    expect(await failure(reverse('x'))).toMatchObject({ status: 404, code: 'invoice_not_found' })
  })

  it('fator que some na medida do insumo deixa o item pendente', async () => {
    await link('0.1', OREGANO)
    expect((await preview(nfeXml())).items[0]).toMatchObject({ ingredient: { ingredient_id: OREGANO }, quantity: null, pending: true })
    for (const factor of ['0', '1000000', '0.1234567', '1e3']) {
      expect(await failure(link(factor))).toMatchObject({ status: 422, code: 'invalid_conversion_factor' })
    }
  })

  it('pagina pela última nota da página anterior', async () => {
    await link('1')
    for (const number of [1, 2]) await receive(nfeXml([{}], { number }))
    const first = await list({ limit: 2 })
    expect(first).toHaveLength(2)
    const rest = await list({ before: first[1]?.invoice_id })
    expect(new Set([...first, ...rest].map((n) => n.number))).toEqual(new Set([1, 2, 987]))
    expect(await failure(list({ before: 'x' }))).toMatchObject({ status: 404 })
    expect(await failure(list({ limit: 0 }))).toMatchObject({ status: 422 })
  })

  it('lê a codificação que o arquivo declara', async () => {
    const latin1 = Uint8Array.from(nfeXml([{}], { encoding: 'ISO-8859-1' }), (char) => char.charCodeAt(0))
    const body = new Blob([latin1], { type: 'application/xml' })
    const read = await apiFetch<InvoicePreview>(`${unitPath()}/invoices/preview`, { method: 'POST', body })
    expect(read.supplier_name).toBe('Hortifruti Fictício Ltda')
  })

  it.each<[string, NfeOptions]>([
    ['consumer_receipt', { model: '65' }],
    ['other_document', { model: '57' }],
    ['test_environment', { environment: '2' }],
    ['canceled', { status: '155' }],
    ['not_authorized', { status: '110' }],
    ['complement', { purpose: '2' }],
    ['adjustment', { purpose: '3' }],
    // A finalidade antes do sentido, como no backend.
    ['return', { purpose: '4', operation: '0' }],
    ['other_purpose', { purpose: '5' }],
    ['inbound', { operation: '0' }],
  ])('nota que não é compra: o motivo é %s', async (reason, options) => {
    const { status, payload } = await apiFailure(preview(nfeXml([{}], options)))
    expect({ status, payload }).toMatchObject({ status: 422, payload: { code: 'invoice_not_accepted', reason } })
  })

  it.each<[string, string, string]>([
    ['não é XML', 'unreadable_invoice', '%PDF-1.7'],
    ['DOCTYPE', 'unreadable_invoice', '<!DOCTYPE a><a/>'],
    ['outro XML', 'unreadable_invoice', '<procEventoNFe/>'],
    ['sem itens', 'invalid_invoice', nfeXml([])],
  ])('recusa %s', async (_name, code, file) => {
    expect(await failure(preview(file))).toMatchObject({ status: 422, code })
  })

  it('arquivo grande demais é 413; RH e outra unidade, 403', async () => {
    expect(await failure(preview('x'.repeat(1024 * 1024 + 1)))).toMatchObject({ status: 413, code: 'invoice_too_large' })
    expect(await failure(preview(nfeXml(), IDS.shopping))).toMatchObject({ status: 403 })
    await loginAs('hr')
    expect(await failure(preview(nfeXml()))).toMatchObject({ status: 403 })
  })
})
