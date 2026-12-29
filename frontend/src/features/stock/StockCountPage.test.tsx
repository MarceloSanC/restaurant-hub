import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Link } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { StockEntry } from '@/shared/api/schema'
import { getTransport, setTransport } from '@/shared/api/transport'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { StockCountPage } from './StockCountPage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const render = async (as: TestAccount = 'manager') => {
  await renderPage(<StockCountPage />, {
    route: `/u/${IDS.centro}/estoque/contagem`,
    path: '/u/:unitId/estoque/contagem',
    as,
  })
  return userEvent.setup()
}
const field = (name: string) => screen.findByRole('textbox', { name })
/** Os lançamentos no servidor, pelo contrato, do mais recente para o mais antigo (id = ordem na semente). */
const ledger = (n: number) =>
  apiFetch<StockEntry[]>(`/units/${IDS.centro}/stock/12000000-0000-4000-8000-00000000000${n}/entries`)
const OIL = 4
const VANILLA = 8
const row = (name: string) => screen.getByRole('textbox', { name }).closest('li') as HTMLElement

describe('StockCountPage', () => {
  it('Enter grava e leva ao insumo seguinte, com o teclado numérico; a linha mostra o contado', async () => {
    const user = await render()
    const oil = await field('Azeite de oliva')
    expect(oil).toHaveAttribute('inputmode', 'decimal')
    await user.type(oil, '8,5{Enter}')
    expect(await field('Essência de baunilha')).toHaveFocus()
    expect(await within(row('Azeite de oliva')).findByText('Contado: 8,5 L')).toBeInTheDocument()
    expect(oil).toHaveValue('')
    expect(screen.getByText('1 de 8 insumos contados agora')).toBeInTheDocument()
    expect((await ledger(OIL))[0]).toMatchObject({ kind: 'count', balance_after: '8.500', delta: '-1.250' })
  })

  it('valor inválido: diz o motivo na linha, com o foco nela, e não grava', async () => {
    const user = await render()
    const vanilla = await field('Essência de baunilha')
    await user.type(vanilla, '9,75{Enter}')
    expect(vanilla).toHaveFocus()
    expect(vanilla).toBeInvalid()
    expect(vanilla).toHaveAccessibleDescription('Em ml a quantidade é um número inteiro.')
    expect(await ledger(VANILLA)).toEqual([])
  })

  it('falha do servidor fica escrita na linha, com o número guardado; tentar de novo grava', async () => {
    const user = await render()
    const real = getTransport()
    setTransport((request) => (request.url.endsWith('/counts') ? Promise.reject(new TypeError('failed to fetch')) : real(request)))
    const oil = await field('Azeite de oliva')
    await user.type(oil, '3{Enter}')
    expect(await within(row('Azeite de oliva')).findByRole('alert')).toHaveTextContent(/Não foi possível conectar/)
    expect(oil).toHaveValue('3')
    setTransport(real)
    await user.click(screen.getByRole('button', { name: 'Salvar contagem de Azeite de oliva' }))
    expect(await within(row('Azeite de oliva')).findByText('Contado: 3 L')).toBeInTheDocument()
  })

  it('a busca esconde linhas sem perder o que foi digitado nelas', async () => {
    const user = await render()
    await user.type(await field('Azeite de oliva'), '4')
    const search = screen.getByRole('searchbox', { name: 'Buscar insumo' })
    await user.type(search, 'limao')
    expect(screen.queryByRole('textbox', { name: 'Azeite de oliva' })).toBeNull()
    await user.clear(search)
    expect(await field('Azeite de oliva')).toHaveValue('4')
  })

  it('avisa antes de sair da página com número por gravar', async () => {
    const user = await render()
    const leave = () => !window.dispatchEvent(new Event('beforeunload', { cancelable: true }))
    const oil = await field('Azeite de oliva')
    expect(leave()).toBe(false)
    await user.type(oil, '4')
    expect(leave()).toBe(true)
    await user.type(oil, '{Enter}')
    await waitFor(() => expect(leave()).toBe(false))
  })

  it('trocar de unidade não leva o que foi digitado nem o contado para a outra', async () => {
    const page = (
      <>
        <Link to={`/u/${IDS.shopping}/estoque/contagem`}>Shopping Norte</Link>
        <StockCountPage />
      </>
    )
    await renderPage(page, { route: `/u/${IDS.centro}/estoque/contagem`, path: '/u/:unitId/estoque/contagem', as: 'owner' })
    const user = userEvent.setup()
    await user.type(await field('Azeite de oliva'), '3{Enter}')
    await within(row('Azeite de oliva')).findByText('Contado: 3 L')
    await user.type(await field('Limão'), '40')
    await user.click(screen.getByRole('link', { name: 'Shopping Norte' }))
    expect(await screen.findByText('Saldo: 8 kg')).toBeInTheDocument()
    expect(await field('Limão')).toHaveValue('')
    expect(within(row('Azeite de oliva')).getByText('Saldo: 4 L')).toBeInTheDocument()
  })

  it.each(['hr', 'employee'] as const)('%s recebe "Acesso negado"', async (role) => {
    await render(role)
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})
