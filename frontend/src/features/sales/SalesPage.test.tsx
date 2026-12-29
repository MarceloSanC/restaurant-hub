import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { spyOnTransport } from '@/test/helpers'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { SalesPage } from './SalesPage'

// Modo LIVE: rota ainda marcada como prevista falharia com "em desenvolvimento".
const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

function LocationProbe() {
  return <span data-testid="location">{useLocation().search}</span>
}
const ui = (
  <>
    <SalesPage />
    <LocationProbe />
  </>
)
const render = (as: TestAccount = 'manager', { query = '', scenario = 'nominal' as 'nominal' | 'empty', unit = IDS.centro } = {}) =>
  renderPage(ui, { route: `/u/${unit}/vendas${query}`, path: '/u/:unitId/vendas', as, scenario })

const days = () => screen.findByRole('list', { name: 'Dias do mês' })
const row = async (date: string) => within(await days()).getByRole('button', { name: new RegExp(date) })
const stat = (label: string) => screen.getByText(label).closest('.rounded-lg') as HTMLElement

beforeEach(() => {
  // Sexta-feira; a casa não abre na segunda (07 e 14), e ninguém importou o dia 15.
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-18T15:00:00Z') })
})
afterEach(() => vi.useRealTimers())

describe('SalesPage: o mês', () => {
  it('dia com venda, dia sem venda e dia não importado se distinguem', async () => {
    await render()
    expect(await row('16/12')).toHaveTextContent(/5 produtos · EyemobileR\$ 1\.827,28/)
    expect(await row('14/12')).toHaveTextContent(/Sem venda/)
    expect(await row('15/12')).toHaveTextContent(/Não importado/)
    expect(await row('18/12')).toHaveTextContent(/Hoje, ainda não importado/)
    // Do dia 1º até hoje, do mais novo para o mais velho; o futuro não aparece como falta.
    const all = within(await days()).getAllByRole('button')
    expect(all).toHaveLength(18)
    expect(all[0]).toHaveTextContent('18/12')
  })

  it('total do mês, dias com venda e quantos faltam (hoje não conta como falta)', async () => {
    await render('owner')
    await days()
    expect(stat('Dias com venda')).toHaveTextContent('14')
    expect(stat('Dias não importados')).toHaveTextContent('1Não entram no total do mês.')
    expect(stat('Total do mês')).toHaveTextContent(/R\$ \d{2}\.\d{3},\d{2}/)
  })

  it('troca de mês pela URL e não passa do mês atual', async () => {
    const user = userEvent.setup()
    await render()
    expect(screen.getByRole('button', { name: 'Próximo mês' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Mês anterior' }))
    expect(screen.getByTestId('location')).toHaveTextContent('?mes=2026-11')
    expect(await row('10/11')).toHaveTextContent('Não importado')
    expect(within(await days()).getAllByRole('button')).toHaveLength(30)
    await user.click(screen.getByRole('button', { name: 'Próximo mês' }))
    expect(screen.getByTestId('location')).not.toHaveTextContent('mes=')
  })

  it.each(['?mes=2027-01', '?mes=2026-13', '?mes=xx', '?dia=2026-02-31'])('URL inválida cai no mês atual, sem dia aberto: %s', async (query) => {
    await render('manager', { query })
    expect(await row('18/12')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('unidade sem nada importado: tudo falta e o total é zero', async () => {
    await render('owner', { unit: IDS.shopping })
    await days()
    expect(stat('Total do mês')).toHaveTextContent('R$ 0,00')
    expect(stat('Dias não importados')).toHaveTextContent('17')
  })

  it('falha ao ler mostra o erro e deixa tentar de novo', async () => {
    const user = userEvent.setup()
    let failing = true
    await render()
    await days()
    const spy = spyOnTransport()
    spy.intercept((request) => (failing && request.url.includes('/sales?') ? { status: 500, body: null } : undefined))
    await user.click(screen.getByRole('button', { name: 'Mês anterior' }))
    const retry = await screen.findByRole('button', { name: /Tentar/ })
    failing = false
    await user.click(retry)
    expect(await row('10/11')).toBeInTheDocument()
  })
})

describe('SalesPage: o dia', () => {
  it('abre pela lista, vai para a URL, e mostra origem, total e o que não tem produto ligado', async () => {
    const user = userEvent.setup()
    await render()
    await user.click(await row('16/12'))
    expect(screen.getByTestId('location')).toHaveTextContent('?dia=2026-12-16')
    const sheet = await screen.findByRole('dialog')
    expect(await within(sheet).findByText(/Sincronizado com o Eyemobile em .* Quem: (Você|Sílvio Barros)\.$/)).toBeInTheDocument()
    expect(await within(sheet).findByText(/1 vendido sem produto ligado: R\$ 579,28/)).toBeInTheDocument()
    const sold = within(sheet).getByRole('list', { name: 'Produtos vendidos' })
    expect(within(sold).getAllByRole('listitem')).toHaveLength(5)
    // Do que mais rendeu para o que menos rendeu.
    expect(within(sold).getAllByRole('listitem')[0]).toHaveTextContent(/Buffet por quilo.*905.*7,25.*Sem produto ligado.*R\$ 579,28/)

    await user.click(within(sheet).getByRole('switch', { name: 'Só sem produto ligado (1)' }))
    expect(within(sold).getAllByRole('listitem')).toHaveLength(1)
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(screen.getByTestId('location')).not.toHaveTextContent('dia=')
  })

  it('leva à baixa do dia no estoque; com o Estoque desligado, não', async () => {
    const { unmount } = await render('manager', { query: '?dia=2026-12-16' })
    expect(await screen.findByRole('link', { name: 'Ver baixa no estoque' })).toHaveAttribute('href', `/u/${IDS.centro}/estoque/baixa?dia=2026-12-16`)
    unmount()
    await renderPage(ui, { route: `/u/${IDS.centro}/vendas?dia=2026-12-16`, path: '/u/:unitId/vendas', as: 'manager', modules: { inventory: false } })
    expect(await screen.findByRole('list', { name: 'Produtos vendidos' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Ver baixa no estoque' })).toBeNull()
  })

  it('dia sem venda e dia não importado dizem coisas diferentes', async () => {
    const { unmount } = await render('manager', { query: '?dia=2026-12-14' })
    expect(await screen.findByText('Sem venda neste dia')).toBeInTheDocument()
    unmount()
    await render('manager', { query: '?dia=2026-12-15' })
    expect(await screen.findByText('Dia não importado')).toBeInTheDocument()
    expect(within(screen.getByRole('dialog')).getByRole('link', { name: 'Importar arquivo' })).toHaveAttribute('href', `/u/${IDS.centro}/vendas/importar`)
  })

  it('sem a lista de produtos, a venda aparece e ninguém é acusado de não ter produto', async () => {
    await render()
    await days()
    const spy = spyOnTransport()
    spy.intercept((request) => (request.url.includes('/products') ? { status: 500, body: null } : undefined))
    await userEvent.setup().click(await row('16/12'))
    const sheet = await screen.findByRole('dialog')
    expect(await within(sheet).findByText('Não deu para conferir os produtos ligados')).toBeInTheDocument()
    expect(within(sheet).getByText('Buffet por quilo')).toBeInTheDocument()
    expect(within(sheet).queryByText('Sem produto ligado')).not.toBeInTheDocument()
  })
})

describe('SalesPage: quem vê faturamento', () => {
  it.each(['hr', 'employee'] as const)('%s: acesso negado, sem nem pedir a venda', async (role) => {
    await render(role, { query: '?dia=2026-12-16' })
    const spy = spyOnTransport()
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Dias do mês' })).not.toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(spy.requests.filter((request) => request.url.includes('/sales'))).toEqual([])
  })
})
