import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Navigate, useLocation } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { Recipe, SaveRecipeRequest } from '@/shared/api/schema'
import { getTransport, setTransport } from '@/shared/api/transport'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { RecipePage } from './RecipePage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const product = (n: number) => `11000000-0000-4000-8000-00000000000${n}`
const ingredient = (n: number) => `12000000-0000-4000-8000-00000000000${n}`
const [MARGHERITA, CALABRESA] = [1, 2] // a segunda, sem ficha
const [TOMATO, CHEESE, FLOUR, OIL, OREGANO] = [1, 2, 3, 4, 5].map(ingredient) as [string, string, string, string, string]

function Products() {
  return <p>Lista de produtos{useLocation().search}</p>
}
const render = async (n: number, as: TestAccount = 'manager') => {
  await renderPage(<RecipePage />, {
    route: `/produtos/${product(n)}/ficha`,
    path: '/produtos/:productId/ficha',
    as,
    extraRoutes: [{ path: '/produtos', element: <Products /> }],
  })
  return userEvent.setup()
}
/** Entra pelo link da baixa do dia, com o caminho de volta no estado. */
const renderFromDepletion = async () => {
  const returnTo = { path: '/u/u1/estoque/baixa?dia=2026-12-16', label: 'Baixa do dia' }
  await renderPage(<Navigate to={`/produtos/${product(CALABRESA)}/ficha`} state={{ returnTo }} replace />, {
    as: 'manager',
    path: '/',
    extraRoutes: [
      { path: '/produtos/:productId/ficha', element: <RecipePage /> },
      { path: '/u/:unitId/estoque/baixa', element: <p>Tela da baixa</p> },
    ],
  })
  return userEvent.setup()
}
const stored = (n: number) => apiFetch<Recipe>(`/products/${product(n)}/recipe`)
const quantities = (recipe: Recipe) => Object.fromEntries(recipe.items.map((i) => [i.ingredient_id, i.quantity]))
const someoneElseSaves = async (n: number, items: SaveRecipeRequest['items']) =>
  apiFetch(`/products/${product(n)}/recipe`, { method: 'PUT', body: { items, expected_version: (await stored(n)).version } })
const field = (name: string) => screen.findByRole('textbox', { name })
const save = () => screen.getByRole('button', { name: 'Salvar ficha' })
async function add(user: ReturnType<typeof userEvent.setup>, id: string) {
  await user.selectOptions(await screen.findByRole('combobox', { name: 'Adicionar insumo' }), id)
  await user.click(screen.getByRole('button', { name: 'Adicionar' }))
}
async function retype(user: ReturnType<typeof userEvent.setup>, name: string, text: string) {
  await user.clear(await field(name))
  if (text) await user.type(await field(name), text)
}

describe('RecipePage', () => {
  it('primeira ficha: adiciona insumos, leva o foco à quantidade, grava e volta aos produtos', async () => {
    const user = await render(CALABRESA)
    expect(await screen.findByText('Pizza calabresa')).toBeInTheDocument()
    expect(screen.getByText('Nenhum insumo na ficha')).toBeInTheDocument()
    await screen.findByRole('combobox', { name: 'Adicionar insumo' })
    await user.click(save())
    expect(screen.getByRole('alert')).toHaveTextContent('Adicione ao menos um insumo à ficha.')

    await add(user, TOMATO)
    const tomato = await field('Tomate italiano')
    expect(tomato).toHaveFocus()
    expect(tomato).toHaveAttribute('inputmode', 'decimal')
    expect(within(screen.getByRole('combobox')).queryByRole('option', { name: 'Tomate italiano' })).toBeNull()
    await user.type(tomato, '0,12')
    await add(user, OREGANO)
    await user.click(save())
    expect(await field('Orégano')).toHaveAccessibleDescription(/Digite a quantidade/)
    expect(await field('Orégano')).toHaveFocus()
    await user.type(await field('Orégano'), '2')
    await user.click(save())
    expect(await screen.findByText('Lista de produtos')).toBeInTheDocument()
    expect(await stored(CALABRESA)).toMatchObject({ version: 1 })
    expect(quantities(await stored(CALABRESA))).toEqual({ [TOMATO]: '0.120', [OREGANO]: '2' })
  })

  it('muda e tira insumo; sem mudança nenhuma, não grava', async () => {
    const user = await render(MARGHERITA)
    expect(await field('Tomate italiano')).toHaveValue('0,12')
    await retype(user, 'Tomate italiano', '0,15')
    await user.click(screen.getByRole('button', { name: 'Tirar Azeite de oliva da ficha' }))
    await user.click(save())
    await screen.findByText('Lista de produtos')
    expect(quantities(await stored(MARGHERITA))).toEqual({ [TOMATO]: '0.150', [CHEESE]: '0.180', [FLOUR]: '0.250' })
  })

  it('salvar sem mudar só volta', async () => {
    const user = await render(MARGHERITA)
    await field('Tomate italiano')
    await user.click(save())
    await screen.findByText('Lista de produtos')
    expect(await stored(MARGHERITA)).toMatchObject({ version: 1 })
  })

  it('esvaziar a ficha avisa o efeito antes de salvar', async () => {
    const user = await render(MARGHERITA)
    await field('Tomate italiano')
    for (const button of screen.getAllByRole('button', { name: /^Tirar/ })) await user.click(button)
    expect(screen.getByText(/volta para a lista dos sem ficha/)).toBeInTheDocument()
    await user.click(save())
    await screen.findByText('Lista de produtos')
    expect(await stored(MARGHERITA)).toMatchObject({ version: 2, items: [] })
  })

  it('outra pessoa salvou no meio: avisa, não grava por cima, e a segunda tentativa guarda as duas edições', async () => {
    const user = await render(MARGHERITA)
    await retype(user, 'Tomate italiano', '0,2')
    await someoneElseSaves(MARGHERITA, [
      { ingredient_id: TOMATO, quantity: '0.12' },
      { ingredient_id: CHEESE, quantity: '0.3' },
      { ingredient_id: OREGANO, quantity: '1' },
    ])
    await user.click(save())
    expect(await screen.findByText('Outra pessoa mudou esta ficha enquanto você editava')).toBeInTheDocument()
    expect(screen.getByText(/Ela gravou: .*0,3 kg de Muçarela/)).toBeInTheDocument()
    expect(await stored(MARGHERITA)).toMatchObject({ version: 2 })
    expect(await field('Tomate italiano')).toHaveValue('0,2')
    expect(await field('Muçarela')).toHaveValue('0,3')
    expect(await field('Orégano')).toHaveValue('1')
    expect(screen.queryByRole('textbox', { name: 'Azeite de oliva' })).toBeNull()

    await user.click(save())
    await screen.findByText('Lista de produtos')
    expect(quantities(await stored(MARGHERITA))).toEqual({ [TOMATO]: '0.200', [CHEESE]: '0.300', [OREGANO]: '1' })
  })

  it('a resposta se perdeu mas gravou: tentar de novo conclui, sem acusar outra pessoa', async () => {
    const user = await render(MARGHERITA)
    await retype(user, 'Tomate italiano', '0,2')
    const real = getTransport()
    setTransport(async (request) => {
      const response = await real(request)
      if (request.method === 'PUT') throw new TypeError('failed to fetch')
      return response
    })
    await user.click(save())
    expect(await screen.findByRole('alert')).toHaveTextContent(/Não foi possível conectar/)
    expect(await field('Tomate italiano')).toHaveValue('0,2')
    setTransport(real)
    await user.click(save())
    await screen.findByText('Lista de produtos')
    expect(await stored(MARGHERITA)).toMatchObject({ version: 2 })
  })

  it('insumo apagado no meio da edição: aponta a linha e deixa tirar', async () => {
    const user = await render(CALABRESA)
    const vanilla = ingredient(8) // sem lançamento: outra pessoa pode apagá-lo
    await add(user, vanilla)
    await user.type(await field('Essência de baunilha'), '5')
    await add(user, OIL)
    await user.type(await field('Azeite de oliva'), '0,01')
    await apiFetch(`/units/${IDS.centro}/ingredients/${vanilla}`, { method: 'DELETE' })
    await user.click(save())
    expect(await screen.findByText(/Um dos insumos foi apagado do cadastro/)).toBeInTheDocument()
    expect(await screen.findByText('Este insumo foi apagado do cadastro. Tire-o da ficha.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Tirar Essência de baunilha da ficha' }))
    await user.click(save())
    await screen.findByText('Lista de produtos')
  })

  it('avisa antes de fechar a página só com mudança por gravar', async () => {
    const user = await render(MARGHERITA)
    const leave = () => !window.dispatchEvent(new Event('beforeunload', { cancelable: true }))
    await field('Tomate italiano')
    expect(leave()).toBe(false)
    await retype(user, 'Tomate italiano', '1')
    await waitFor(() => expect(leave()).toBe(true))
  })

  it('produto que não existe explica; RH e funcionário recebem "Acesso negado"', async () => {
    const view = await renderPage(<RecipePage />, { route: '/produtos/x/ficha', path: '/produtos/:productId/ficha', as: 'manager' })
    expect(await screen.findByText(/Este produto não foi encontrado/)).toBeInTheDocument()
    view.unmount()
    for (const role of ['hr', 'employee'] as const) {
      const denied = await renderPage(<RecipePage />, { route: `/produtos/${product(1)}/ficha`, path: '/produtos/:productId/ficha', as: role })
      expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
      denied.unmount()
    }
  })
})

describe('RecipePage: vinda da baixa do dia', () => {
  it('salvar e voltar levam de volta ao dia, e não à lista de produtos', async () => {
    const user = await renderFromDepletion()
    expect(await screen.findByRole('link', { name: 'Baixa do dia' })).toHaveAttribute('href', '/u/u1/estoque/baixa?dia=2026-12-16')
    await add(user, TOMATO)
    await retype(user, 'Tomate italiano', '0,1')
    await user.click(save())
    expect(await screen.findByText('Tela da baixa')).toBeInTheDocument()
  })
})
