import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import { nfeXml } from '@/test/nfe'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { InvoicesPage } from './InvoicesPage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const TOMATO = '12000000-0000-4000-8000-000000000001'
const render = async (as: TestAccount = 'owner', unit = IDS.centro) => {
  const view = await renderPage(<InvoicesPage />, { route: `/u/${unit}/estoque/notas`, path: '/u/:unitId/estoque/notas', as })
  return { user: userEvent.setup(), view }
}
const receive = async (numbers: number[]) => {
  await apiFetch(`/units/${IDS.centro}/supplier-items`, {
    method: 'PUT',
    body: { supplier_tax_id: '11222333000181', item_code: 'TOM-01', item_unit: 'CX', ingredient_id: TOMATO, factor: '20' },
  })
  for (const number of numbers) {
    await apiFetch(`/units/${IDS.centro}/invoices`, { method: 'POST', body: new Blob([nfeXml([{}], { number })], { type: 'application/xml' }) })
  }
}
/** Fechar o estorno sem confirmar relê a lista. */
const reread = async (user: ReturnType<typeof userEvent.setup>) => {
  await user.click(screen.getByRole('button', { name: /Estornar nota nº 987/ }))
  await user.click(await screen.findByRole('button', { name: 'Cancelar' }))
}
const cardOf = async (text: RegExp) => within((await screen.findByText(text)).closest('li') as HTMLElement)

describe('InvoicesPage', () => {
  it('lista e estorna uma nota, com quem e quando', async () => {
    const { user } = await render()
    await screen.findByText(/Nota nº 987/)
    await receive([556])
    await reread(user)
    const card = await cardOf(/Nota nº 556, série 1 · CNPJ 11\.222\.333\/0001-81/)
    expect(card.getByText(/^Lançada em · Você$/)).toBeInTheDocument()
    await user.click(card.getByRole('button', { name: 'Estornar nota nº 556 de Hortifruti Fictício Ltda' }))
    expect(await screen.findByText(/a mesma nota pode ser lançada de novo/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Estornar nota' }))
    await waitFor(async () => expect((await cardOf(/Nota nº 556/)).getByText('Estornada')).toBeInTheDocument())
    expect((await cardOf(/Nota nº 556/)).getByText(/^Estornada em · Você$/)).toBeInTheDocument()
    expect((await cardOf(/Nota nº 556/)).queryByRole('button')).toBeNull()
  })

  it('diz o nome de quem lançou', async () => {
    await render()
    expect((await cardOf(/Nota nº 987/)).getByText(/^Lançada em · Rafael Torres$/)).toBeInTheDocument()
  })

  it('mostra o que veio na nota e não é estoque', async () => {
    const { user } = await render()
    await screen.findByText(/Nota nº 987/)
    await apiFetch(`/units/${IDS.centro}/supplier-items/not-stock`, {
      method: 'PUT',
      body: { supplier_tax_id: '11222333000181', item_code: 'FRETE', item_unit: 'UN', not_stock: true },
    })
    const lines = [{ code: 'FRETE', description: 'FRETE ENTREGA', unit: 'UN', quantity: '1.0000', total: '35.00' }]
    await apiFetch(`/units/${IDS.centro}/invoices`, { method: 'POST', body: new Blob([nfeXml(lines, { number: 557 })], { type: 'application/xml' }) })
    await reread(user)
    const card = await cardOf(/Nota nº 557/)
    await user.click(card.getByText('1 item não é estoque'))
    expect(card.getByRole('listitem')).toHaveTextContent(/FRETE ENTREGA \(1 UN · R\$\s35,00\)/)
    expect((await cardOf(/Nota nº 987/)).queryByText(/não é estoque/)).toBeNull()
  })

  it('nota com contagem depois: explica por que não estorna', async () => {
    const { user } = await render()
    await user.click(await screen.findByRole('button', { name: /Estornar nota nº 987/ }))
    await user.click(await screen.findByRole('button', { name: 'Estornar nota' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/Depois desta nota houve contagem/)
  })

  it('página cheia oferece as mais antigas, sem repetir nem pular nota', async () => {
    const { user } = await render()
    await screen.findByText(/Nota nº 987/)
    expect(screen.queryByRole('button', { name: 'Ver notas mais antigas' })).toBeNull()
    await receive(Array.from({ length: 50 }, (_, i) => 2001 + i))
    await reread(user)
    await user.click(await screen.findByRole('button', { name: 'Ver notas mais antigas' }))
    await screen.findByText(/Nota nº 987/)
    expect(screen.getAllByText(/^Nota nº/)).toHaveLength(51)
    expect(screen.queryByRole('button', { name: 'Ver notas mais antigas' })).toBeNull()
  })

  it('unidade sem nota explica como começar; RH e funcionário não entram', async () => {
    const empty = await render('owner', IDS.shopping)
    expect(await screen.findByText('Nenhuma nota lançada nesta unidade')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Lançar nota' })).toHaveAttribute('href', `/u/${IDS.shopping}/estoque/notas/nova`)
    empty.view.unmount()
    for (const role of ['hr', 'employee'] as const) {
      const denied = await render(role)
      expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
      expect(screen.queryByRole('link', { name: 'Lançar nota' })).toBeNull()
      denied.view.unmount()
    }
  })
})
