import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { afterEach, describe, expect, it } from 'vitest'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { IDS, installMock, loginAs, Providers, setServerModules, TEST_ACCOUNTS, type TestAccount } from '@/test/render'
import { routes } from './router'

/**
 * O roteador REAL (as mesmas `routes` do app) num MemoryRouter. As afirmações são sobre
 * a URL e sobre peças da fundação (shell, 404, telas de auth) — não sobre o conteúdo das
 * páginas de feature, que evoluem em outras frentes.
 */
async function renderApp(route: string, as: TestAccount | null, modules?: Record<string, boolean>) {
  installMock()
  if (modules) setServerModules(modules)
  if (as) await loginAs(as)
  const router = createMemoryRouter(routes, { initialEntries: [route] })
  render(
    <Providers>
      <RouterProvider router={router} />
    </Providers>,
  )
  return router
}

/** As páginas são lazy: a primeira renderização de cada chunk paga o import — espera folgada. */
const SLOW = { timeout: 8000 }
const findHeading = (name: string) => screen.findByRole('heading', { level: 1, name }, SLOW)
const findShell = () => screen.findByRole('navigation', { name: 'Navegação principal' }, SLOW)
const settle = (assertion: () => void) => waitFor(assertion, SLOW)

const pathOf = (router: ReturnType<typeof createMemoryRouter>) => `${router.state.location.pathname}${router.state.location.search}`

afterEach(() => {
  setTransport(fetchTransport)
})

describe('rotas protegidas', () => {
  it.each(['/', '/funcoes', `/u/${IDS.centro}/equipe?inativos=1`, '/configuracoes/aparencia', '/rota/que/nao/existe'])(
    'anônimo em %s → /login guardando o destino em state.from',
    async (route) => {
      const router = await renderApp(route, null)
      await settle(() => expect(router.state.location.pathname).toBe('/login'))
      expect(router.state.location.state).toEqual({ from: route })
      expect(await findHeading('Entrar')).toBeInTheDocument()
    },
  )

  it('com sessão, a rota protegida renderiza dentro do shell', async () => {
    const router = await renderApp('/funcoes', 'manager')
    expect(await findShell()).toBeInTheDocument()
    expect(pathOf(router)).toBe('/funcoes')
    expect(screen.getByRole('main')).toBeInTheDocument()
  })
})

describe('rotas públicas', () => {
  it('/login com sessão ativa leva ao início', async () => {
    const router = await renderApp('/login', 'owner')
    await settle(() => expect(router.state.location.pathname).toBe('/'))
  })

  it('/esqueci-senha é pública', async () => {
    const router = await renderApp('/esqueci-senha', null)
    expect(await findHeading('Redefinir senha')).toBeInTheDocument()
    expect(pathOf(router)).toBe('/esqueci-senha')
  })

  it('/definir-senha é pública (o path fixo do link que o backend envia) e lê ?token=', async () => {
    const router = await renderApp('/definir-senha?token=abc', null)
    expect(await findHeading('Defina sua senha')).toBeInTheDocument()
    expect(pathOf(router)).toBe('/definir-senha?token=abc')
  })

  it('/definir-senha continua acessível com sessão ativa (trocar a senha pelo link, logado)', async () => {
    const router = await renderApp('/definir-senha?token=abc', 'manager')
    expect(await findHeading('Defina sua senha')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/definir-senha')
  })

  it('/definir-senha sem token mostra o estado de link inválido', async () => {
    await renderApp('/definir-senha', null)
    expect(await findHeading('Link inválido ou expirado')).toBeInTheDocument()
  })
})

describe('rotas do shell', () => {
  it('rota desconhecida → página 404 DENTRO do shell, mantendo a URL', async () => {
    const router = await renderApp('/nao/existe', 'owner')
    expect(await findHeading('Página não encontrada')).toBeInTheDocument()
    expect(screen.getByText(/“\/nao\/existe”/)).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Navegação principal' })).toBeInTheDocument()
    expect(pathOf(router)).toBe('/nao/existe')
  })

  it('subrota desconhecida de unidade também cai no 404', async () => {
    await renderApp(`/u/${IDS.centro}/nao-existe`, 'owner')
    expect(await findHeading('Página não encontrada')).toBeInTheDocument()
  })

  it('/minha-escala?semana= (o path fixo do link do e-mail de publicação) abre para o funcionário', async () => {
    const router = await renderApp('/minha-escala?semana=2026-11-02', 'employee')
    expect(await findHeading('Minha escala')).toBeInTheDocument()
    expect(await screen.findByRole('heading', { level: 2, name: /^02\/11/ }, SLOW)).toBeInTheDocument()
    expect(pathOf(router)).toBe('/minha-escala?semana=2026-11-02')
  })

  it('/u/:unitId (índice) redireciona para a equipe da unidade', async () => {
    const router = await renderApp(`/u/${IDS.shopping}`, 'owner')
    await settle(() => expect(router.state.location.pathname).toBe(`/u/${IDS.shopping}/equipe`))
  })

  it('entrar numa rota de unidade lembra a unidade para a próxima visita (por usuário)', async () => {
    await renderApp(`/u/${IDS.shopping}/equipe`, 'owner')
    await settle(() => expect(window.localStorage.getItem(`rh:last-unit:${IDS.users.owner}`)).toBe(JSON.stringify(IDS.shopping)))
  })

  it.each([`escalas`, `escalas/s1`, `escalas/s1/editar`, `calendario`])('/u/…/%s (tela antiga) redireciona para a Escala', async (old) => {
    const router = await renderApp(`/u/${IDS.centro}/${old}`, 'owner')
    await findShell()
    await settle(() => expect(router.state.location.pathname).toBe(`/u/${IDS.centro}/escala`))
  })

  it('/u/…/escalas/:id/imprimir (link antigo) leva à mesma folha de impressão', async () => {
    const router = await renderApp(`/u/${IDS.centro}/escalas/s1/imprimir`, 'owner')
    await findShell()
    await settle(() => expect(router.state.location.pathname).toBe(`/u/${IDS.centro}/escala/s1/imprimir`))
  })

  it.each([
    'funcoes',
    'minha-escala',
    'produtos',
    'produtos/importar',
    'produtos/11000000-0000-4000-8000-000000000001/ficha',
    'hub',
    'modulos',
    'modulos/inventory',
    'plataforma/restaurantes',
    'plataforma/assinaturas',
    `u/${IDS.centro}/equipe`,
    `u/${IDS.centro}/equipe/novo`,
    `u/${IDS.centro}/equipe/e1`,
    `u/${IDS.centro}/escala`,
    `u/${IDS.centro}/escala/s1/imprimir`,
    `u/${IDS.centro}/ponto`,
    `u/${IDS.centro}/estoque`,
    `u/${IDS.centro}/estoque/contagem`,
    `u/${IDS.centro}/estoque/notas`,
    `u/${IDS.centro}/estoque/notas/nova`,
    `u/${IDS.centro}/estoque/baixa`,
    `u/${IDS.centro}/estoque/reposicao`,
    `u/${IDS.centro}/mesas`,
    `u/${IDS.centro}/mesas/qr-codes`,
    `u/${IDS.centro}/mesas/caixa`,
    `u/${IDS.centro}/cozinha`,
    `u/${IDS.centro}/cardapio`,
    'cardapio',
    `u/${IDS.centro}/vendas`,
    `u/${IDS.centro}/vendas/importar`,
    'configuracoes/unidades',
    'configuracoes/usuarios',
    'configuracoes/escala',
    'configuracoes/ponto',
    'configuracoes/modulos',
    'configuracoes/assinatura',
    'configuracoes/aparencia',
    'configuracoes/conta',
    'configuracoes/sistema',
  ])('/%s está mapeada (não cai no 404)', async (path) => {
    const router = await renderApp(`/${path}`, 'owner')
    await findShell()
    await settle(() => expect(screen.queryByLabelText('Carregando')).toBeNull())
    expect(screen.queryByRole('heading', { name: 'Página não encontrada' })).toBeNull()
    expect(router.state.location.pathname).toBe(`/${path}`)
  })
})

describe('tela fixa da cozinha', () => {
  it('abre sem menu nem cabeçalho, e exige login', async () => {
    await renderApp(`/u/${IDS.centro}/cozinha/tela-cheia`, 'employee')
    expect(await screen.findByRole('heading', { level: 1, name: /^Cozinha/ }, SLOW)).toBeInTheDocument()
    expect(screen.queryByRole('navigation', { name: 'Navegação principal' })).toBeNull()
    expect(screen.getByRole('link', { name: 'Sair da tela cheia' })).toHaveAttribute('href', `/u/${IDS.centro}/cozinha`)
  })

  it('sem sessão, vai ao login', async () => {
    const router = await renderApp(`/u/${IDS.centro}/cozinha/tela-cheia`, null)
    await settle(() => expect(router.state.location.pathname).toBe('/login'))
  })
})

describe('cadastro público', () => {
  it.each([
    ['cadastro', 'Cadastre seu restaurante'],
    ['termos', 'Termos de uso'],
    ['confirmar-cadastro?token=abc', 'Confirme seu cadastro'],
  ])('/%s abre sem login', async (path, heading) => {
    await renderApp(`/${path}`, null)
    expect(await screen.findByRole('heading', { level: 1, name: heading }, SLOW)).toBeInTheDocument()
  })

  it('quem já está logado não cai no cadastro', async () => {
    const router = await renderApp('/cadastro', 'owner')
    await findShell()
    expect(router.state.location.pathname).toBe('/')
  })
})

describe('módulo desligado', () => {
  it.each([
    ['produtos', 'Estoque', 'inventory'],
    ['produtos/11000000-0000-4000-8000-000000000001/ficha', 'Estoque', 'inventory'],
    [`u/${IDS.centro}/estoque`, 'Estoque', 'inventory'],
    [`u/${IDS.centro}/estoque/contagem`, 'Estoque', 'inventory'],
    [`u/${IDS.centro}/ponto`, 'Ponto', 'timeclock'],
    [`u/${IDS.centro}/ponto/pessoas`, 'Ponto', 'timeclock'],
    ['configuracoes/ponto', 'Ponto', 'timeclock'],
    ['hub', 'Hub de análise', 'hub'],
    ['cardapio', 'Pedidos em mesa', 'ordering'],
    [`u/${IDS.centro}/cardapio`, 'Pedidos em mesa', 'ordering'],
  ])('/%s explica que o módulo %s está desligado, e o dono tem como ligar', async (path, label, module) => {
    const router = await renderApp(`/${path}`, 'owner', { [module]: false })
    expect(await screen.findByText(`O módulo ${label} está desligado`, undefined, SLOW)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Abrir Configurações › Módulos' })).toHaveAttribute('href', '/configuracoes/modulos')
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    expect(router.state.location.pathname).toBe(`/${path}`)
  })

  it('com o Estoque desligado, Produtos segue abrindo para o cardápio, sem a ficha técnica', async () => {
    await renderApp('/produtos', 'manager', { inventory: false, ordering: true })
    expect(await screen.findByRole('button', { name: 'Editar Pizza margherita' }, SLOW)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Ficha técnica/ })).toBeNull()
    expect(screen.queryByText('Sem ficha')).toBeNull()
  })

  it('o gerente, que não liga módulo, é mandado ao dono', async () => {
    await renderApp('/produtos', 'manager', { inventory: false })
    expect(await screen.findByText('Quem liga e desliga os módulos é o dono do restaurante.', undefined, SLOW)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Abrir Configurações › Módulos' })).toBeNull()
  })

  it('em Configurações, a seção do módulo desligado sai do menu', async () => {
    await renderApp('/configuracoes/conta', 'owner', { timeclock: false })
    const sections = await screen.findByRole('navigation', { name: 'Seções de configuração' }, SLOW)
    expect(sections).toHaveTextContent('Módulos')
    expect(sections).not.toHaveTextContent('Ponto')
  })
})

describe('login pelo roteador real', () => {
  async function signIn(account: TestAccount) {
    const user = userEvent.setup()
    await user.type(await screen.findByLabelText(/e-mail/i, undefined, SLOW), TEST_ACCOUNTS[account])
    await user.type(screen.getByLabelText(/senha/i), 'demo1234')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))
  }

  it('sem destino guardado, o login leva ao início', async () => {
    const router = await renderApp('/login', null)
    await signIn('manager')
    await settle(() => expect(router.state.location.pathname).toBe('/'))
    expect(await findShell()).toBeInTheDocument()
  })

  it('/configuracoes (índice) do dono leva à primeira seção', async () => {
    const owner = await renderApp('/configuracoes', 'owner')
    await settle(() => expect(owner.state.location.pathname).toBe('/configuracoes/unidades'))
  })
})
