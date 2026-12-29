import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Navigate, useLocation } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { Product, ProductPage, ProductWithoutRecipe } from '@/shared/api/schema'
import { renderPage, type TestAccount } from '@/test/render'
import { ProductsPage } from './ProductsPage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const render = async (as: TestAccount = 'manager', { route = '/produtos', scenario = 'nominal' as 'nominal' | 'empty' } = {}) => {
  await renderPage(<ProductsPage />, { route, path: '/produtos', as, scenario })
  return userEvent.setup()
}
type User = ReturnType<typeof userEvent.setup>

const ready = () => screen.findByRole('heading', { level: 3, name: 'Pizza margherita' })
const groups = () => screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)
const card = (name: string) => screen.getByRole('heading', { level: 3, name }).closest('li') as HTMLElement
/** O produto como está no servidor, pelo contrato. */
async function stored(name: string): Promise<Product> {
  const { products } = await apiFetch<ProductPage>('/products', { query: { include_inactive: true, limit: 200 } })
  const found = products.find((p) => p.name === name)
  if (!found) throw new Error(`sem o produto ${name}`)
  return found
}
/** A edição de outra pessoa, que entra no servidor sem esta tela saber. */
async function someoneElseEdits(name: string, change: Partial<Product>): Promise<void> {
  const { id, version, ...fields } = await stored(name)
  await apiFetch(`/products/${id}`, { method: 'PUT', body: { ...fields, ...change, expected_version: version } })
}

async function openEdit(user: User, name: string) {
  await ready()
  await user.click(screen.getByRole('button', { name: `Editar ${name}` }))
  return screen.findByRole('dialog')
}
async function retype(user: User, field: HTMLElement, text: string) {
  await user.clear(field)
  await user.type(field, text)
}

describe('ProductsPage — lista', () => {
  it('agrupa por grupo, os sem grupo no fim, com o código do caixa', async () => {
    await render()
    await ready()
    expect(groups()).toEqual(['Bebidas2', 'Massas2', 'Pizzas3', 'Sem grupo1'])
    expect(within(card('Pizza margherita')).getByText('Cód. 101')).toBeInTheDocument()
    expect(within(card('Suco de laranja')).getByText('Sem código')).toBeInTheDocument()
    expect(screen.getByText('8 produtos')).toBeInTheDocument()
    expect(screen.queryByText('Prévia')).toBeNull()
  })

  it('busca por nome, grupo ou código', async () => {
    const user = await render()
    await ready()
    const search = screen.getByRole('searchbox', { name: /Buscar por nome/ })
    const shown = () => screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)
    await user.type(search, 'tiramisu')
    expect(shown()).toEqual(['Tiramisù'])
    await retype(user, search, 'massas')
    expect(shown()).toEqual(['Lasanha à bolonhesa', 'Nhoque ao sugo'])
    await retype(user, search, '301')
    expect(shown()).toEqual(['Refrigerante lata'])
  })

  it('traz todas as páginas do servidor', async () => {
    await render('owner', { route: '/produtos?desativados=1' })
    await ready()
    // Mais de uma página (200 por vez).
    for (let i = 0; i < 250; i++) await apiFetch('/products', { method: 'POST', body: { name: `Extra ${i}` } })
    await userEvent.click(screen.getByRole('switch', { name: 'Mostrar desativados' }))
    expect(await screen.findByText('258 produtos')).toBeInTheDocument()
  })

  it('lista vazia convida a cadastrar', async () => {
    await render('owner', { scenario: 'empty' })
    expect(await screen.findByText('Nenhum produto à venda')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Novo produto' }).length).toBeGreaterThan(0)
  })

  it.each(['hr', 'employee'] as const)('%s recebe "Acesso negado"', async (role) => {
    await render(role)
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Novo produto' })).toBeNull()
  })
})

describe('ProductsPage — ficha técnica', () => {
  const names = () => screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)

  it('marca e filtra os sem ficha; o link da ficha leva o filtro para a volta', async () => {
    const user = await render()
    await ready()
    expect(await within(card('Pizza calabresa')).findByText('Sem ficha')).toBeInTheDocument()
    expect(within(card('Pizza margherita')).queryByText('Sem ficha')).toBeNull()
    await user.click(screen.getByRole('switch', { name: 'Só sem ficha (5)' }))
    expect(names()).toEqual(['Refrigerante lata', 'Suco de laranja', 'Pizza calabresa', expect.stringContaining('quatro queijos'), 'Tiramisù'])
    const link = screen.getByRole('link', { name: 'Ficha técnica de Pizza calabresa' })
    expect(link).toHaveAttribute('href', '/produtos/11000000-0000-4000-8000-000000000002/ficha')
  })

  it('com todas as fichas prontas, o filtro diz isso', async () => {
    await render('manager', { route: '/produtos?sem-ficha=1' })
    await screen.findByRole('heading', { level: 3, name: 'Pizza calabresa' })
    const item = { ingredient_id: '12000000-0000-4000-8000-000000000001', quantity: '0.1' }
    for (const { product_id } of await apiFetch<ProductWithoutRecipe[]>('/products-without-recipe')) {
      await apiFetch(`/products/${product_id}/recipe`, { method: 'PUT', body: { items: [item], expected_version: 0 } })
    }
    // Qualquer gravação de produto relê as duas listas.
    await userEvent.click(screen.getByRole('button', { name: 'Desativar Tiramisù' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Desativar produto' }))
    expect(await screen.findByText('Todo produto à venda tem ficha técnica')).toBeInTheDocument()
  })
})

describe('ProductsPage — cadastrar e editar', () => {
  it('cadastra só com o nome; grupo e código vazios viram ausência', async () => {
    const user = await render()
    await ready()
    await user.click(screen.getByRole('button', { name: 'Novo produto' }))
    const dialog = await screen.findByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Cadastrar produto' }))
    expect(await within(dialog).findByText('Digite o nome do produto.')).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText(/Nome/), 'Taxa de rolha')
    await user.click(within(dialog).getByRole('button', { name: 'Cadastrar produto' }))
    expect(await screen.findByRole('heading', { level: 3, name: 'Taxa de rolha' })).toBeInTheDocument()
    expect(await stored('Taxa de rolha')).toMatchObject({ group: null, pos_code: null, active: true })
  })

  it('código de outro produto, mesmo desativado: explica e guarda o que foi digitado', async () => {
    const user = await render()
    const dialog = await openEdit(user, 'Tiramisù')
    await retype(user, within(dialog).getByLabelText(/Código no caixa/), '303')
    await user.click(within(dialog).getByRole('button', { name: 'Salvar produto' }))
    expect(await within(dialog).findByText(/já é de outro produto, que pode estar desativado/)).toBeInTheDocument()
    expect(within(dialog).getByLabelText(/Código no caixa/)).toHaveValue('303')
    expect((await stored('Tiramisù')).pos_code).toBe('401')
  })

  it('outra pessoa salvou antes: avisa, guarda o que foi digitado e não desfaz o que ela mudou', async () => {
    const user = await render()
    const dialog = await openEdit(user, 'Pizza margherita')
    await someoneElseEdits('Pizza margherita', { group: 'Clássicas' })

    await retype(user, within(dialog).getByLabelText(/Nome/), 'Pizza marguerita')
    await user.click(within(dialog).getByRole('button', { name: 'Salvar produto' }))
    expect(await within(dialog).findByText('Outra pessoa mudou este produto enquanto você editava')).toBeInTheDocument()
    expect(dialog).toHaveTextContent('Agora ele está assim: Pizza margherita, grupo Clássicas, código 101.')
    expect(within(dialog).getByLabelText(/Nome/)).toHaveValue('Pizza marguerita')
    expect(within(dialog).getByLabelText(/Grupo/)).toHaveValue('Clássicas')
    expect(await stored('Pizza margherita')).toMatchObject({ version: 2 })

    await user.click(within(dialog).getByRole('button', { name: 'Salvar produto' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(await stored('Pizza marguerita')).toMatchObject({ group: 'Clássicas', pos_code: '101', version: 3 })
  })
})

describe('ProductsPage — trazer do Eyemobile', () => {
  it.each([true, false])('com Vendas ligada=%s', async (pos) => {
    await renderPage(<ProductsPage />, { route: '/produtos', path: '/produtos', as: 'manager', modules: { pos } })
    await ready()
    const link = screen.queryByRole('link', { name: 'Trazer do Eyemobile' })
    if (pos) expect(link).toHaveAttribute('href', '/produtos/importar')
    else expect(link).toBeNull()
  })
})

describe('ProductsPage — desativar e reativar', () => {
  it('desativado sai da lista, aparece em "Mostrar desativados" e volta com os mesmos dados', async () => {
    const user = await render()
    await ready()
    await user.click(screen.getByRole('button', { name: 'Desativar Nhoque ao sugo' }))
    await user.click(await screen.findByRole('button', { name: 'Desativar produto' }))
    await waitFor(() => expect(screen.queryByRole('heading', { level: 3, name: 'Nhoque ao sugo' })).toBeNull())
    expect(await stored('Nhoque ao sugo')).toMatchObject({ active: false, group: 'Massas', pos_code: '202' })

    await user.click(screen.getByRole('switch', { name: 'Mostrar desativados' }))
    await screen.findByRole('heading', { level: 3, name: 'Nhoque ao sugo' })
    expect(within(card('Nhoque ao sugo')).getByText('Desativado')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Reativar Nhoque ao sugo' }))
    await user.click(await screen.findByRole('button', { name: 'Reativar produto' }))
    await waitFor(() => expect(within(card('Nhoque ao sugo')).queryByText('Desativado')).toBeNull())
    expect(await stored('Nhoque ao sugo')).toMatchObject({ active: true, group: 'Massas', pos_code: '202' })
  })

  it('mudou no meio: recusa, relê, e a segunda tentativa não desfaz a edição da outra pessoa', async () => {
    const user = await render()
    await ready()
    await user.click(screen.getByRole('button', { name: 'Desativar Tiramisù' }))
    await someoneElseEdits('Tiramisù', { group: 'Sobremesas' })
    await user.click(await screen.findByRole('button', { name: 'Desativar produto' }))
    expect(await screen.findByText(/Ele está assim: Tiramisù, grupo Sobremesas, código 401/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Desativar produto' }))
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
    expect(await stored('Tiramisù')).toMatchObject({ active: false, group: 'Sobremesas', version: 3 })
  })
})

describe('ProductsPage — vindo da baixa do dia', () => {
  const back = { path: '/u/u1/estoque/baixa?dia=2026-12-16', label: 'Baixa do dia' }
  function Probe() {
    const { pathname, state } = useLocation()
    return <span data-testid="location">{JSON.stringify({ pathname, state })}</span>
  }
  /** Entra pelo link, como na tela da baixa: o estado vai junto. */
  const enter = async () => {
    await renderPage(<Navigate to="/produtos?codigo=905&nome=Buffet+por+quilo" state={{ returnTo: back }} replace />, {
      route: '/',
      path: '/',
      as: 'manager',
      extraRoutes: [
        { path: '/produtos', element: <ProductsPage /> },
        { path: '/produtos/:id/ficha', element: <Probe /> },
      ],
    })
    return userEvent.setup()
  }

  it('abre o cadastro com o código e o nome do caixa, e segue para a ficha', async () => {
    const user = await enter()
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByLabelText(/Nome/)).toHaveValue('Buffet por quilo')
    expect(within(dialog).getByLabelText(/Código no caixa/)).toHaveValue('905')
    await user.click(within(dialog).getByRole('button', { name: 'Cadastrar produto' }))
    const { id } = await waitFor(() => stored('Buffet por quilo'))
    expect(JSON.parse((await screen.findByTestId('location')).textContent ?? '')).toEqual({ pathname: `/produtos/${id}/ficha`, state: { returnTo: back } })
  })

  it('cancelar fecha de vez, e o "voltar" continua levando à baixa', async () => {
    const user = await enter()
    await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    await ready()
    await user.type(screen.getByRole('searchbox', { name: /Buscar por nome/ }), 'pizza')
    expect(screen.getByRole('link', { name: 'Baixa do dia' })).toHaveAttribute('href', back.path)
  })
})
