import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { addDays, today } from '@/shared/lib/datetime'
import { createMemoryRouter, RouterProvider, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchTransport, setTransport } from '@/shared/api/transport'

const envState = vi.hoisted(() => ({ apiBaseUrl: 'http://api.test', apiMode: 'mock' as 'mock' | 'live', mockScenario: undefined }))
vi.mock('@/shared/config/env', () => ({ env: envState }))

import { RequireAuth } from '@/entities/session'
import { readStoredSession, spyOnTransport } from '@/test/helpers'
import { IDS, installMock, loginAs, Providers, setServerModules, setServerSubscription, type TestAccount } from '@/test/render'
import { AppShell } from './AppShell'

function Where({ label }: { label: string }) {
  const location = useLocation()
  return (
    <p data-testid="onde">
      {label} | {location.pathname} | {JSON.stringify(location.state)}
    </p>
  )
}

/** O shell na MESMA composição do app: atrás do RequireAuth, com as páginas trocadas por sondas. */
async function renderShell(route: string, as: TestAccount, modules?: Record<string, boolean>) {
  installMock()
  if (modules) setServerModules(modules)
  await loginAs(as)
  const router = createMemoryRouter(
    [
      { path: '/login', element: <Where label="login" /> },
      {
        path: '/',
        element: (
          <RequireAuth>
            <AppShell />
          </RequireAuth>
        ),
        children: [
          { index: true, element: <Where label="início" /> },
          { path: 'u/:unitId/*', element: <Where label="unidade" /> },
          { path: '*', element: <Where label="página" /> },
        ],
      },
    ],
    { initialEntries: [route] },
  )
  render(
    <Providers>
      <RouterProvider router={router} />
    </Providers>,
  )
  return { router, user: userEvent.setup() }
}

const sidebar = () => screen.getByRole('navigation', { name: 'Navegação principal' })
const navLabels = () =>
  within(sidebar())
    .getAllByRole('link')
    .map((link) => link.textContent)

beforeEach(() => {
  envState.apiMode = 'mock'
})

afterEach(() => {
  setTransport(fetchTransport)
  document.documentElement.classList.remove('dark')
})

describe('AppShell — estrutura e acessibilidade', () => {
  it('tem "Pular para o conteúdo" apontando para o <main>, que recebe foco programático', async () => {
    await renderShell('/', 'owner')
    const skip = screen.getByRole('link', { name: 'Pular para o conteúdo' })
    expect(skip).toHaveAttribute('href', '#conteudo')
    const main = screen.getByRole('main')
    expect(main).toHaveAttribute('id', 'conteudo')
    expect(main).toHaveAttribute('tabindex', '-1')
    expect(document.body.querySelector('a')).toBe(skip)
  })

  it('renderiza a página filha dentro do <main>', async () => {
    await renderShell('/funcoes', 'owner')
    expect(within(screen.getByRole('main')).getByTestId('onde')).toHaveTextContent('página | /funcoes')
  })

  it('marca o item da rota atual (aria-current)', async () => {
    await renderShell('/funcoes', 'manager')
    expect(await within(sidebar()).findByRole('link', { name: 'Funções' })).toHaveAttribute('aria-current', 'page')
    expect(within(sidebar()).getByRole('link', { name: 'Início' })).not.toHaveAttribute('aria-current')
  })

  it('a marca leva ao início', async () => {
    await renderShell('/funcoes', 'owner')
    expect(screen.getByRole('link', { name: 'Restaurant Hub — início' })).toHaveAttribute('href', '/')
  })

  it('mostra o restaurante no rodapé da barra lateral', async () => {
    await renderShell('/', 'owner')
    expect(await screen.findByText('Cantina Bella Vista')).toBeInTheDocument()
    expect(screen.queryByText('Unidades do diretório local')).toBeNull()
  })
})

describe('AppShell — navegação por papel', () => {
  it('dono: a seção da unidade usa a primeira unidade visível e leva o id no link', async () => {
    await renderShell('/', 'owner')
    const team = await within(sidebar()).findByRole('link', { name: 'Equipe' })
    expect(team).toHaveAttribute('href', `/u/${IDS.centro}/equipe`)
    expect(within(sidebar()).getByText('Centro')).toBeInTheDocument()
    await waitFor(() => expect(navLabels()).toEqual([
      'Início',
      'Equipe',
      'Escala',
      'Ponto',
      'Estoque',
      'Vendas',
      'Mesas',
      'Cozinha',
      'Cardápio',
      'Entregas',
      'Minha escala',
      'Funções',
      'Produtos',
      'Hub de análise',
      'Configurações',
    ]))
  })

  it('RH: sem hub e sem "em breve"', async () => {
    await renderShell('/', 'hr')
    await within(sidebar()).findByRole('link', { name: 'Equipe' })
    await waitFor(() =>
      expect(navLabels()).toEqual(['Início', 'Equipe', 'Escala', 'Ponto', 'Mesas', 'Cozinha', 'Cardápio', 'Minha escala', 'Funções', 'Configurações']),
    )
  })

  it('funcionário de uma unidade: mesas, cozinha, cardápio e a própria escala; sem seletor de unidade', async () => {
    await renderShell('/', 'employee')
    await within(sidebar()).findByRole('link', { name: 'Mesas' })
    expect(navLabels()).toEqual(['Início', 'Mesas', 'Cozinha', 'Cardápio', 'Minha escala', 'Configurações'])
    expect(screen.queryByRole('button', { name: 'Trocar de unidade' })).toBeNull()
  })

  it('admin da plataforma: escolher empresa e restaurantes; sem seletor de unidade nem rodapé de restaurante', async () => {
    await renderShell('/', 'admin')
    expect(await within(sidebar()).findByRole('link', { name: 'Restaurantes' })).toHaveAttribute('href', '/plataforma/restaurantes')
    expect(navLabels()).toEqual(['Escolher empresa', 'Restaurantes', 'Assinaturas', 'Configurações'])
    expect(screen.queryByRole('button', { name: 'Trocar de unidade' })).toBeNull()
    expect(screen.queryByText('Cantina Bella Vista')).toBeNull()
  })

  it('a unidade do path manda nos links da navegação', async () => {
    await renderShell(`/u/${IDS.shopping}/escala`, 'owner')
    const team = await within(sidebar()).findByRole('link', { name: 'Equipe' })
    expect(team).toHaveAttribute('href', `/u/${IDS.shopping}/equipe`)
    await waitFor(() => expect(within(sidebar()).getByText('Shopping Norte')).toBeInTheDocument())
    expect(within(sidebar()).getByRole('link', { name: /^Escala$/ })).toHaveAttribute('aria-current', 'page')
  })

  it('mostra só os módulos ligados no servidor, para todo papel', async () => {
    await renderShell('/', 'manager', { hub: false, inventory: false, delivery: false })
    expect(await within(sidebar()).findByRole('link', { name: /Ponto/ })).toBeInTheDocument()
    for (const name of [/Hub de análise/, 'Estoque', 'Produtos', 'Entregas']) {
      expect(within(sidebar()).queryByRole('link', { name })).toBeNull()
    }
  })

  it('enquanto a leitura não chega, o módulo desligado não pisca no menu', async () => {
    installMock()
    await loginAs('owner')
    const spy = spyOnTransport()
    spy.intercept((r) => (r.url.endsWith('/module-settings') ? new Promise(() => {}) : undefined))
    render(
      <Providers>
        <RouterProvider router={createMemoryRouter([{ path: '*', element: <AppShell /> }])} />
      </Providers>,
    )
    expect(await within(sidebar()).findByRole('link', { name: 'Escala' })).toBeInTheDocument()
    expect(within(sidebar()).queryByRole('link', { name: 'Estoque' })).toBeNull()
    expect(within(sidebar()).queryByRole('link', { name: /Hub de análise/ })).toBeNull()
  })
})

describe('AppShell — seletor de unidade', () => {
  async function switchTo(user: ReturnType<typeof userEvent.setup>, unitName: string) {
    await user.click(await screen.findByRole('button', { name: 'Trocar de unidade' }))
    await user.click(await screen.findByRole('menuitem', { name: new RegExp(unitName) }))
  }

  it('mostra a unidade em foco e lista as visíveis, marcando a atual', async () => {
    const { user } = await renderShell(`/u/${IDS.centro}/equipe`, 'owner')
    const trigger = await screen.findByRole('button', { name: 'Trocar de unidade' })
    await waitFor(() => expect(trigger).toHaveTextContent('Centro'))
    await user.click(trigger)
    const items = await screen.findAllByRole('menuitem')
    expect(items.map((i) => i.textContent)).toEqual(['Centroatual', 'Shopping Norte'])
  })

  it('trocar de unidade preserva a seção: /u/A/escala → /u/B/escala', async () => {
    const { router, user } = await renderShell(`/u/${IDS.centro}/escala`, 'owner')
    await switchTo(user, 'Shopping Norte')
    await waitFor(() => expect(router.state.location.pathname).toBe(`/u/${IDS.shopping}/escala`))
    expect(window.localStorage.getItem(`rh:last-unit:${IDS.users.owner}`)).toBe(JSON.stringify(IDS.shopping))
  })

  it('numa página de detalhe, volta para a listagem da seção (o id do detalhe é de outra unidade)', async () => {
    const { router, user } = await renderShell(`/u/${IDS.centro}/equipe/funcionario-1`, 'owner')
    await switchTo(user, 'Shopping Norte')
    await waitFor(() => expect(router.state.location.pathname).toBe(`/u/${IDS.shopping}/equipe`))
  })

  it('fora de uma rota de unidade, leva à equipe da unidade escolhida', async () => {
    const { router, user } = await renderShell('/funcoes', 'owner')
    await switchTo(user, 'Shopping Norte')
    await waitFor(() => expect(router.state.location.pathname).toBe(`/u/${IDS.shopping}/equipe`))
  })

  it('gerente só vê as unidades em que é membro', async () => {
    const { user } = await renderShell('/', 'manager')
    await user.click(await screen.findByRole('button', { name: 'Trocar de unidade' }))
    expect((await screen.findAllByRole('menuitem')).map((i) => i.textContent)).toEqual(['Centroatual'])
  })

  it('unidade do path fora do alcance: o seletor convida a escolher', async () => {
    await renderShell(`/u/${IDS.shopping}/equipe`, 'manager')
    expect(await screen.findByRole('button', { name: 'Trocar de unidade' })).toHaveTextContent('Escolha a unidade')
  })
})

describe('AppShell — menu da conta', () => {
  it('mostra o nome, o e-mail e o papel', async () => {
    const { user } = await renderShell('/', 'hr')
    const trigger = screen.getByRole('button', { name: 'Menu da conta' })
    await waitFor(() => expect(trigger).toHaveTextContent('Patrícia Gomes'))
    await user.click(trigger)
    const menu = await screen.findByRole('menu')
    expect(menu).toHaveTextContent('Patrícia Gomesrh@bellavista.dev')
    expect(menu).toHaveTextContent('RH')
  })

  it('conta sem nome: o e-mail aparece uma vez', async () => {
    const { user } = await renderShell('/', 'admin')
    const trigger = screen.getByRole('button', { name: 'Menu da conta' })
    await waitFor(() => expect(trigger).toHaveTextContent('admin@restauranthub.dev'))
    await user.click(trigger)
    expect(within(await screen.findByRole('menu')).getAllByText('admin@restauranthub.dev')).toHaveLength(1)
  })

  it('"Minha conta" leva à seção de conta das configurações', async () => {
    const { router, user } = await renderShell('/', 'owner')
    await user.click(screen.getByRole('button', { name: 'Menu da conta' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Minha conta' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/configuracoes/conta'))
  })

  it('alterna o tema e o rótulo acompanha', async () => {
    const { user } = await renderShell('/', 'owner')
    await user.click(screen.getByRole('button', { name: 'Menu da conta' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Tema escuro' }))
    expect(document.documentElement).toHaveClass('dark')
    await user.click(screen.getByRole('button', { name: 'Menu da conta' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Tema claro' }))
    expect(document.documentElement).not.toHaveClass('dark')
  })

  it('"Sair" revoga a sessão no servidor, limpa o storage e leva ao login', async () => {
    const { router, user } = await renderShell('/funcoes', 'manager')
    const spy = spyOnTransport()
    await screen.findByText('Cantina Bella Vista')
    await user.click(screen.getByRole('button', { name: 'Menu da conta' }))
    const refreshToken = readStoredSession()?.refreshToken
    await user.click(await screen.findByRole('menuitem', { name: 'Sair' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
    expect(spy.to('/auth/logout', 'POST')[0]?.body).toEqual({ refresh_token: refreshToken })
    expect(readStoredSession()).toBeNull()
    expect(screen.queryByRole('navigation', { name: 'Navegação principal' })).toBeNull()
  })
})

describe('AppShell — modo de dados', () => {
  it('modo demonstração: selo visível no topo', async () => {
    await renderShell('/', 'owner')
    expect(within(screen.getByRole('banner')).getByText('Demonstração')).toBeInTheDocument()
  })

  it('modo live: sem selo; restaurante, e-mail e unidades vêm do GET /me', async () => {
    envState.apiMode = 'live'
    const { user } = await renderShell('/', 'manager')
    expect(await screen.findByText('Cantina Bella Vista')).toBeInTheDocument()
    expect(screen.queryByText('Demonstração')).toBeNull()
    expect(await within(sidebar()).findByRole('link', { name: 'Equipe' })).toHaveAttribute('href', `/u/${IDS.centro}/equipe`)
    expect(screen.getByRole('button', { name: 'Menu da conta' })).toHaveTextContent('Rafael Torres')
    // O gerente atua só no Centro: o Shopping Norte não entra no seletor.
    await user.click(await screen.findByRole('button', { name: 'Trocar de unidade' }))
    expect((await screen.findAllByRole('menuitem')).map((i) => i.textContent)).toEqual(['Centroatual'])
  })
})

describe('AppShell — menu no celular', () => {
  it('"Abrir menu" abre a navegação num diálogo nomeado; escolher um destino o fecha', async () => {
    const { router, user } = await renderShell('/', 'owner')
    await within(sidebar()).findByRole('link', { name: 'Funções' })
    await user.click(screen.getByRole('button', { name: 'Abrir menu' }))
    const dialog = await screen.findByRole('dialog', { name: 'Menu' })
    expect(dialog).toHaveAccessibleDescription('Navegação principal')
    await user.click(within(dialog).getByRole('link', { name: 'Funções' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/funcoes'))
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Menu' })).toBeNull())
  })
})

describe('AppShell — aviso da assinatura', () => {
  async function renderWith(as: TestAccount, dates: Parameters<typeof setServerSubscription>[0], route = '/funcoes', blocks = true) {
    installMock()
    setServerSubscription({ billing_day: 1, ...dates }, { blocks_writes: blocks })
    await loginAs(as)
    render(
      <Providers>
        <RouterProvider router={createMemoryRouter([{ path: '*', element: <AppShell /> }], { initialEntries: [route] })} />
      </Providers>,
    )
    await screen.findByText('Cantina Bella Vista')
  }
  const notice = () => screen.findByRole('region', { name: 'Situação da assinatura' })

  it('suspensa: o dono vê que só consulta e o caminho para pagar', async () => {
    await renderWith('owner', { paid_through: addDays(today(), -30) })
    expect(await notice()).toHaveTextContent('Assinatura suspensa: o restaurante só pode consultar')
    expect(within(await notice()).getByRole('link', { name: 'Ver assinatura e pagar' })).toHaveAttribute('href', '/configuracoes/assinatura')
  })

  it('em atraso: diz a partir de quando só vai consultar', async () => {
    await renderWith('owner', { paid_through: addDays(today(), -2) })
    expect(await notice()).toHaveTextContent('Assinatura em atraso')
    expect(await notice()).toHaveTextContent(/a partir de \d{2}\/\d{2}\/\d{4} o restaurante só vai poder consultar/)
  })

  it('com o bloqueio desligado no servidor, não promete bloqueio', async () => {
    await renderWith('owner', { paid_through: addDays(today(), -30) }, '/funcoes', false)
    expect(await notice()).toHaveTextContent('Assinatura suspensa')
    expect(await notice()).not.toHaveTextContent('só pode consultar')
  })

  it('o gerente não recebe o aviso nem pergunta pela assinatura', async () => {
    installMock()
    const spy = spyOnTransport()
    await loginAs('manager')
    render(
      <Providers>
        <RouterProvider router={createMemoryRouter([{ path: '*', element: <AppShell /> }])} />
      </Providers>,
    )
    await screen.findByText('Cantina Bella Vista')
    expect(spy.to('/subscription')).toHaveLength(0)
    expect(screen.queryByRole('region', { name: 'Situação da assinatura' })).toBeNull()
  })

  it('a tela da assinatura já traz o aviso: a faixa não o repete', async () => {
    await renderWith('owner', { paid_through: addDays(today(), -30) }, '/configuracoes/assinatura')
    expect(screen.queryByRole('region', { name: 'Situação da assinatura' })).toBeNull()
  })
})
