import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { spyOnTransport } from '@/test/helpers'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { SalesPage } from './SalesPage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const SYNCS = `/units/${IDS.centro}/sales/syncs`
const user = userEvent.setup()
async function open(as: TestAccount = 'manager', unit: string = IDS.centro) {
  await renderPage(<SalesPage />, { route: `/u/${unit}/vendas`, path: '/u/:unitId/vendas', as })
  await user.click(await screen.findByRole('button', { name: 'Sincronizar' }))
  return screen.findByRole('dialog', { name: 'Sincronizar com o Eyemobile' })
}
const pick = (first: string, last: string) => {
  fireEvent.change(screen.getByLabelText(/Primeiro dia/), { target: { value: first } })
  fireEvent.change(screen.getByLabelText(/Último dia/), { target: { value: last } })
}
const rows = (name: string) => within(screen.getByRole('list', { name })).getAllByRole('listitem').map((li) => li.textContent?.replace(/\s/g, ' '))
const refuse = (status: number, code: string) => ({ status, body: { detail: 'texto do servidor', type: 'pos_error', code } })

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-18T15:00:00Z') })
})
afterEach(() => vi.useRealTimers())

describe('SyncDialog', () => {
  it('avisa o que substitui, grava, e mostra o total anterior e o novo', async () => {
    const dialog = await open()
    pick('2026-12-14', '2026-12-16')
    expect(await within(dialog).findByText('2 dias já têm venda gravada')).toBeInTheDocument()
    expect(rows('Dias a sincronizar')).toEqual([
      expect.stringMatching(/14\/12\/2026Substituiagora sem venda$/),
      expect.stringMatching(/15\/12\/2026Novo$/),
      expect.stringMatching(/16\/12\/2026Substituiagora R\$ 1\.827,28$/),
    ])
    const spy = spyOnTransport()
    await user.click(within(dialog).getByRole('button', { name: 'Sincronizar e substituir 2 dias' }))
    expect(await screen.findByRole('dialog', { name: 'Venda de 3 dias gravada' })).toBeInTheDocument()
    expect(spy.to(SYNCS, 'POST').map((r) => r.body)).toEqual([{ first_day: '2026-12-14', last_day: '2026-12-16' }])
    expect(rows('O que foi gravado')).toEqual([
      expect.stringMatching(/Substituídoera sem venda → sem venda$/),
      expect.stringMatching(/GravadoR\$ [\d.]+,\d{2}$/),
      expect.stringMatching(/Substituídoera R\$ 1\.827,28 → R\$ 1\.827,28$/),
    ])
    await user.click(screen.getByRole('button', { name: 'Concluir' }))
    // A lista do mês já mostra o dia que faltava.
    await waitFor(() => expect(screen.getByRole('button', { name: /15\/12/ })).toHaveTextContent('5 produtos'))
  })

  it.each([
    ['2026-12-10', '2026-12-17', 'Escolha até 7 dias de cada vez.'],
    ['2026-12-17', '2026-12-16', 'O último dia é antes do primeiro.'],
    ['2026-12-18', '2026-12-19', 'Este dia ainda não chegou.'],
    ['', '2026-12-16', 'Escolha o primeiro dia.'],
  ])('período %s a %s não se envia', async (first, last, problem) => {
    const dialog = await open()
    pick(first, last)
    expect(within(dialog).getByRole('alert')).toHaveTextContent(problem)
    expect(within(dialog).getByRole('button', { name: 'Sincronizar' })).toBeDisabled()
  })

  it('sete dias cabem, e o de hoje vem com aviso', async () => {
    const dialog = await open('owner')
    pick('2026-12-12', '2026-12-18')
    expect(await within(dialog).findByRole('button', { name: /^Sincronizar e substituir 5 dias$/ })).toBeEnabled()
    expect(within(dialog).getByText('Hoje ainda não acabou')).toBeInTheDocument()
  })

  it('diz o dia em que ficou o arquivo, as devoluções e as vendas que não fecham', async () => {
    const dialog = await open()
    spyOnTransport().intercept((request) =>
      request.url.includes('/syncs')
        ? { status: 200, body: { days: [], kept_days: ['2026-12-17'], refund_count: 2, unmatched_sale_count: 1 } }
        : undefined,
    )
    await user.click(await within(dialog).findByRole('button', { name: /^Sincronizar e/ }))
    const result = await screen.findByRole('dialog', { name: 'Nenhum dia mudou' })
    expect(result).toHaveTextContent(/não tem venda em 17\/12\/2026/)
    expect(result).toHaveTextContent('2 devoluções não descontadas')
    expect(result).toHaveTextContent('1 venda com valor diferente')
  })

  it.each([
    [409, 'sales_feed_credentials_refused', /recusou as chaves/],
    [409, 'credential_unreadable', /gravá-las de novo/],
    [409, 'sales_feed_shop_not_found', /não está mais na conta/],
    [502, 'sales_feed_unexpected_answer', /não reconhece/],
    [502, 'sales_feed', /não reconhece/],
    [503, 'sales_feed_busy', /pedidos demais/],
    [503, 'sales_feed_unavailable', /não respondeu/],
    [503, 'credential_encryption_not_configured', /não está pronto/],
  ])('%i %s: a causa pelo código, e nada foi gravado', async (status, code, message) => {
    const dialog = await open()
    spyOnTransport().intercept((request) => (request.url.includes('/syncs') ? refuse(status, code) : undefined))
    await user.click(await within(dialog).findByRole('button', { name: /^Sincronizar e/ }))
    const alert = await within(dialog).findByRole('alert')
    expect(alert).toHaveTextContent('Nenhum dia foi gravado')
    expect(alert).toHaveTextContent(message)
    expect(alert).not.toHaveTextContent('texto do servidor')
  })

  it('erro sem código não promete que nada foi gravado', async () => {
    const dialog = await open()
    spyOnTransport().intercept((request) => (request.url.includes('/syncs') ? { status: 500, body: null } : undefined))
    await user.click(await within(dialog).findByRole('button', { name: /^Sincronizar e/ }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Não deu para sincronizar')
  })

  it('unidade sem loja: o dono vai para a configuração', async () => {
    const dialog = await open('owner', IDS.shopping)
    await user.click(await within(dialog).findByRole('button', { name: 'Sincronizar 1 dia' }))
    expect(await within(dialog).findByText(/ainda não está ligada a uma loja/)).toBeInTheDocument()
    expect(within(dialog).getByRole('link', { name: 'Configurar' })).toHaveAttribute('href', '/configuracoes/eyemobile')
  })

  it('o gerente não recebe o atalho da configuração, que é só do dono', async () => {
    const dialog = await open('manager')
    spyOnTransport().intercept((request) => (request.url.includes('/syncs') ? refuse(409, 'pos_connection_missing') : undefined))
    await user.click(await within(dialog).findByRole('button', { name: /^Sincronizar e/ }))
    expect(await within(dialog).findByText(/O dono as grava em/)).toBeInTheDocument()
    expect(within(dialog).queryByRole('link', { name: 'Configurar' })).not.toBeInTheDocument()
  })
})
