import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { InvoicePreview, ReceivedInvoice, StockItem } from '@/shared/api/schema'
import { getTransport, setTransport } from '@/shared/api/transport'
import { nfeXml, type NfeLine, type NfeOptions } from '@/test/nfe'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { ReceiveInvoicePage } from './ReceiveInvoicePage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const TOMATO = '12000000-0000-4000-8000-000000000001'
const FLOUR = '12000000-0000-4000-8000-000000000003'
const TOMATO_BOX: NfeLine = { code: 'TOM-01', description: 'TOMATE ITALIANO CX 20KG', unit: 'CX', quantity: '2.0000', total: '180.00' }

const render = async (as: TestAccount = 'manager') => {
  await renderPage(<ReceiveInvoicePage />, {
    route: `/u/${IDS.centro}/estoque/notas/nova`,
    path: '/u/:unitId/estoque/notas/nova',
    as,
    extraRoutes: [{ path: '/u/:unitId/estoque/notas', element: <p>Lista de notas</p> }],
  })
  return userEvent.setup()
}
type User = ReturnType<typeof userEvent.setup>
const xml = (lines?: NfeLine[], options?: NfeOptions) => new File([nfeXml(lines, options)], 'nota.xml', { type: 'text/xml' })
const choose = async (user: User, file: File) => user.upload(await screen.findByLabelText(/Arquivo XML da nota|Trocar o arquivo/), file)
const balance = async (id: string) =>
  Number((await apiFetch<StockItem[]>(`/units/${IDS.centro}/stock`)).find((i) => i.ingredient_id === id)?.balance)
const received = () => apiFetch<ReceivedInvoice[]>(`/units/${IDS.centro}/invoices`)
const launch = () => screen.findByRole('button', { name: 'Lançar no estoque' })
const link = (factor = '20', ingredient_id = TOMATO) =>
  apiFetch(`/units/${IDS.centro}/supplier-items`, {
    method: 'PUT',
    body: { supplier_tax_id: '11222333000181', item_code: 'TOM-01', item_unit: 'CX', ingredient_id, factor },
  })

describe('ReceiveInvoicePage', () => {
  it('escolhe o XML, liga o item com a conversão, lança; na próxima nota ele já vem ligado', async () => {
    const user = await render()
    const [before, notes] = [await balance(TOMATO), (await received()).length]
    await choose(user, xml([TOMATO_BOX]))

    expect(await screen.findByRole('heading', { name: 'Hortifruti Fictício Ltda' })).toBeInTheDocument()
    expect(screen.getByText(/CNPJ 11\.222\.333\/0001-81 · nota nº 1234, série 1/)).toBeInTheDocument()
    expect(screen.getByText('Cantina Fictícia')).toBeInTheDocument()
    expect(screen.getByText(/Confira se é o seu restaurante/)).toBeInTheDocument()
    expect(screen.getByText('Nada entra no estoque até você lançar')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Sair sem lançar' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Falta ligar 1 item' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Ligar TOMATE ITALIANO CX 20KG' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Ligar item a um insumo' }))
    await user.click(dialog.getByRole('button', { name: 'Ligar item' }))
    expect(dialog.getByText('Escolha o insumo.')).toBeInTheDocument()
    await dialog.findByRole('option', { name: 'Tomate italiano' })
    await user.selectOptions(dialog.getByRole('combobox', { name: /Insumo/ }), TOMATO)
    await user.click(dialog.getByRole('button', { name: 'Ligar item' }))
    const factor = dialog.getByRole('textbox', { name: /Quanto de Tomate italiano vem em 1 CX\?/ })
    expect(factor).toHaveAccessibleDescription('Digite a quantidade.')
    expect(factor).toHaveFocus()
    await user.type(factor, '20')
    expect(dialog.getByText(/2 CX na nota =/)).toHaveTextContent('2 CX na nota = 40 kg no estoque.')
    await user.click(dialog.getByRole('button', { name: 'Ligar item' }))

    const ready = within(await screen.findByRole('region', { name: 'Prontos (1)' }))
    expect(ready.getByRole('listitem')).toHaveTextContent('+40 kg de Tomate italiano (1 CX = 20 kg)')
    expect(ready.getByRole('listitem')).toHaveTextContent(/2 CX · R\$\s180,00/)
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(await balance(TOMATO)).toBe(before)

    await user.click(await launch())
    expect(await screen.findByText('Lista de notas')).toBeInTheDocument()
    expect(await balance(TOMATO)).toBeCloseTo(before + 40, 3)
    expect(await received()).toHaveLength(notes + 1)
  })

  it('item já ligado vem pronto, e dá para trocar a conversão', async () => {
    const user = await render()
    await link()
    await choose(user, xml([TOMATO_BOX], { number: 77 }))
    expect(await launch()).toBeEnabled()
    await user.click(screen.getByRole('button', { name: 'Trocar insumo de TOMATE ITALIANO CX 20KG' }))
    const dialog = within(await screen.findByRole('dialog'))
    const factor = dialog.getByRole('textbox', { name: /vem em 1 CX/ })
    expect(factor).toHaveValue('20')
    await user.clear(factor)
    await user.type(factor, '22,5')
    await user.click(dialog.getByRole('button', { name: 'Ligar item' }))
    expect(await screen.findByText('+45 kg')).toBeInTheDocument()
  })

  it('cadastra o insumo que falta sem sair da nota; unidade igual já sugere 1', async () => {
    const user = await render()
    await choose(user, xml([{ code: 'QJ-9', description: 'QUEIJO CANASTRA', unit: 'KG', quantity: '3.5000', total: '210.00' }]))
    await user.click(await screen.findByRole('button', { name: 'Ligar QUEIJO CANASTRA' }))
    await user.click(screen.getByRole('button', { name: 'Novo insumo' }))
    const form = within(await screen.findByRole('dialog', { name: 'Novo insumo' }))
    await user.type(form.getByLabelText(/Nome do insumo/), 'Queijo canastra')
    await user.selectOptions(form.getByLabelText(/Contado em/), 'kg')
    await user.click(form.getByRole('button', { name: 'Cadastrar insumo' }))
    const factor = await screen.findByRole('textbox', { name: /Quanto de Queijo canastra vem em 1 KG/ })
    expect(factor).toHaveValue('1')
    await user.click(screen.getByRole('button', { name: 'Ligar item' }))
    expect(await screen.findByText('+3,5 kg')).toBeInTheDocument()
  })

  it('conversão que não cabe no estoque não é gravada', async () => {
    const user = await render()
    await choose(user, xml([{ ...TOMATO_BOX, quantity: '0.0100' }]))
    await user.click(await screen.findByRole('button', { name: /^Ligar TOMATE/ }))
    await screen.findByRole('option', { name: 'Tomate italiano' })
    await user.selectOptions(screen.getByRole('combobox', { name: /Insumo/ }), TOMATO)
    await user.type(screen.getByRole('textbox', { name: /vem em 1 CX/ }), '0,001')
    await user.click(screen.getByRole('button', { name: 'Ligar item' }))
    expect(screen.getByText('Com esse número, a quantidade não cabe no estoque. Confira.')).toBeInTheDocument()
  })

  it.each<[string, () => File, RegExp]>([
    ['cancelada', () => xml([{}], { status: '101' }), /foi cancelada pelo fornecedor/],
    ['de devolução', () => xml([{}], { purpose: '4' }), /é de devolução, não de compra/],
    ['PDF', () => new File(['%PDF-1.7'], 'danfe.xml'), /o PDF \(DANFE\) e o aviso de cancelamento não servem/],
  ])('recusa explicada: nota %s', async (_, file, reason) => {
    const user = await render()
    await choose(user, file())
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Esta nota não pode ser lançada')
    expect(alert).toHaveTextContent(reason)
    expect(screen.queryByRole('button', { name: 'Lançar no estoque' })).toBeNull()
    // Trocar pelo arquivo certo segue sem recarregar.
    await choose(user, xml())
    expect(await screen.findByRole('heading', { name: 'Hortifruti Fictício Ltda' })).toBeInTheDocument()
  })

  it('arquivo grande demais nem sai do aparelho', async () => {
    const user = await render()
    await choose(user, new File([new Uint8Array(1024 * 1024 + 1)], 'x.xml'))
    expect(await screen.findByRole('alert')).toHaveTextContent(/passa de 1 MB/)
  })

  it('nota repetida avisa e não oferece lançar', async () => {
    const user = await render()
    await link()
    await apiFetch(`/units/${IDS.centro}/invoices`, { method: 'POST', body: new Blob([nfeXml()], { type: 'application/xml' }) })
    await choose(user, xml())
    expect(await screen.findByText('Esta nota já deu entrada no estoque')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Lançar|Falta/ })).toBeNull()
    expect(screen.getByRole('link', { name: 'Ver notas de compra' })).toHaveAttribute('href', `/u/${IDS.centro}/estoque/notas`)
  })

  it('a resposta se perdeu: diz que é seguro repetir, e repetir não conta duas vezes', async () => {
    const user = await render()
    await link()
    const before = await balance(TOMATO)
    await choose(user, xml())
    await launch()
    const real = getTransport()
    setTransport(async (request) => {
      const response = await real(request)
      if (request.url.endsWith('/invoices')) throw new TypeError('failed to fetch')
      return response
    })
    await user.click(await launch())
    expect(await screen.findByRole('alert')).toHaveTextContent('a mesma nota não conta duas vezes')
    setTransport(real)
    await user.click(await launch())
    expect(await screen.findByText('Esta nota já deu entrada no estoque')).toBeInTheDocument()
    expect(await balance(TOMATO)).toBeCloseTo(before + 40, 3)
  })

  it('a ligação mudou durante a conferência: explica e mostra o item pendente', async () => {
    const user = await render()
    await link()
    await choose(user, xml([{ ...TOMATO_BOX, quantity: '0.0100' }]))
    await launch()
    await link('0.001', FLOUR)
    await user.click(await launch())
    expect(await screen.findByText(/Alguém mudou uma ligação desta nota/)).toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Falta ligar 1 item' })).toBeDisabled())
    expect(screen.getByText(/a quantidade não cabe no estoque\. Corrija a conversão/)).toBeInTheDocument()
  })

  it('marca o frete como fora do estoque, lança sem ele, e na próxima nota ele já vem marcado', async () => {
    const user = await render()
    await link()
    const before = await balance(TOMATO)
    const freight: NfeLine = { code: 'FRETE', description: 'FRETE ENTREGA', unit: 'UN', quantity: '1.0000', total: '35.00' }
    await choose(user, xml([TOMATO_BOX, freight], { number: 81 }))
    // Sem escolha de ninguém, o item segura a nota.
    expect(await screen.findByRole('button', { name: 'Falta ligar 1 item' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Não é estoque: FRETE ENTREGA' }))

    const leftOut = within(await screen.findByRole('region', { name: 'Não é estoque (1)' }))
    expect(leftOut.getByRole('listitem')).toHaveTextContent('FRETE ENTREGA')
    expect(screen.queryByRole('region', { name: /Falta ligar/ })).toBeNull()
    await user.click(await launch())
    expect(await screen.findByText('Lista de notas')).toBeInTheDocument()
    expect(await balance(TOMATO)).toBeCloseTo(before + 40, 3)
    expect((await received())[0]?.not_stock_items).toEqual([
      { item_number: 2, item_code: 'FRETE', description: 'FRETE ENTREGA', item_unit: 'UN', sold_quantity: '1.0000', total: '35.00' },
    ])
    const next = await apiFetch<InvoicePreview>(`/units/${IDS.centro}/invoices/preview`, {
      method: 'POST',
      body: new Blob([nfeXml([freight], { number: 82 })], { type: 'application/xml' }),
    })
    expect(next.items[0]).toMatchObject({ not_stock: true, pending: false })
  })

  it('desfaz a marca, e liga a um insumo direto do item marcado', async () => {
    const user = await render()
    await choose(user, xml([TOMATO_BOX]))
    const markIt = async () => user.click(await screen.findByRole('button', { name: /^Não é estoque: TOMATE/ }))
    await markIt()
    await user.click(await screen.findByRole('button', { name: /^Desfazer: TOMATE/ }))
    expect(await screen.findByRole('button', { name: 'Falta ligar 1 item' })).toBeDisabled()

    await markIt()
    await screen.findByRole('region', { name: 'Não é estoque (1)' })
    await user.click(screen.getByRole('button', { name: /^Ligar TOMATE/ }))
    await screen.findByRole('option', { name: 'Tomate italiano' })
    await user.selectOptions(screen.getByRole('combobox', { name: /Insumo/ }), TOMATO)
    await user.type(screen.getByRole('textbox', { name: /vem em 1 CX/ }), '20')
    await user.click(screen.getByRole('button', { name: 'Ligar item' }))
    expect(await screen.findByRole('region', { name: 'Prontos (1)' })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: /Não é estoque/ })).toBeNull()
  })

  it('a marca que não gravou explica, e o item continua pendente', async () => {
    const user = await render()
    await choose(user, xml([TOMATO_BOX]))
    const real = getTransport()
    setTransport((request) => (request.url.endsWith('/not-stock') ? Promise.reject(new TypeError('failed to fetch')) : real(request)))
    await user.click(await screen.findByRole('button', { name: /^Não é estoque: TOMATE/ }))
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Falta ligar 1 item' })).toBeDisabled()
    setTransport(real)
  })

  it('RH e funcionário recebem "Acesso negado"', async () => {
    for (const role of ['hr', 'employee'] as const) {
      const view = await renderPage(<ReceiveInvoicePage />, { route: `/u/${IDS.centro}/estoque/notas/nova`, path: '/u/:unitId/estoque/notas/nova', as: role })
      expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
      view.unmount()
    }
  })
})
