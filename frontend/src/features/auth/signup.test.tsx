import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactElement } from 'react'
import { useLocation } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { TokenResponse } from '@/shared/api/schema'
import { spyOnTransport } from '@/test/helpers'
import { getServerDb, renderPage, TEST_ACCOUNTS } from '@/test/render'
import { ConfirmSignupPage } from './ConfirmSignupPage'
import { LoginPage } from './LoginPage'
import { SignupPage } from './SignupPage'
import { TermsPage } from './TermsPage'

function Where() {
  const { pathname, search } = useLocation()
  return <p>em {pathname + search}</p>
}

const renderPublic = (ui: ReactElement, path: string, before?: () => void) => renderPage(ui, { route: path, path, as: null, before })
async function renderSignup() {
  const view = await renderPublic(<SignupPage />, '/cadastro')
  await screen.findByLabelText(/Nome do restaurante/)
  return view
}
const renderConfirm = (query = '') =>
  renderPage(<ConfirmSignupPage />, {
    route: `/confirmar-cadastro${query}`,
    path: '/confirmar-cadastro',
    as: null,
    extraRoutes: [{ path: '/definir-senha', element: <Where /> }],
  })

async function fill(email: string) {
  const user = userEvent.setup()
  await user.type(screen.getByLabelText(/Nome do restaurante/), 'Pizzaria do Bairro')
  await user.type(screen.getByLabelText(/Seu nome/), 'Rita Lima')
  await user.type(screen.getByLabelText(/^E-mail/), email)
  await user.click(screen.getByRole('checkbox', { name: 'Li e aceito os termos de uso' }))
  return user
}
const send = (user: ReturnType<typeof userEvent.setup>) => user.click(screen.getByRole('button', { name: 'Cadastrar restaurante' }))

afterEach(() => {
  vi.restoreAllMocks()
})

describe('SignupPage', () => {
  it('manda o cadastro com a versão dos termos aceita', async () => {
    await renderSignup()
    const spy = spyOnTransport()
    await send(await fill('rita@pizzaria.com'))
    expect(await screen.findByRole('heading', { name: 'Confira seu e-mail' })).toBeInTheDocument()
    expect(spy.to('/signups', 'POST')[0]?.body).toEqual({
      restaurant_name: 'Pizzaria do Bairro',
      owner_name: 'Rita Lima',
      email: 'rita@pizzaria.com',
      accepted_terms_version: 'rascunho',
    })
    expect(spy.to('/signups', 'POST')[0]?.headers.Authorization).toBeUndefined()
  })

  it('a resposta é a mesma com ou sem conta no e-mail', async () => {
    const texts: string[] = []
    for (const email of ['rita@pizzaria.com', TEST_ACCOUNTS.owner]) {
      const { container, unmount } = await renderSignup()
      await send(await fill(email))
      await screen.findByRole('heading', { name: 'Confira seu e-mail' })
      texts.push(container.innerHTML.replaceAll(email, '<e-mail>'))
      unmount()
    }
    expect(texts[0]).toBe(texts[1])
  })

  it('sem aceitar os termos, aponta a caixa e não chama o servidor', async () => {
    await renderSignup()
    const spy = spyOnTransport()
    await userEvent.click(screen.getByRole('button', { name: 'Cadastrar restaurante' }))
    expect(await screen.findByText('Para se cadastrar, é preciso aceitar os termos de uso.')).toHaveAttribute('role', 'alert')
    expect(screen.getByRole('checkbox', { name: 'Li e aceito os termos de uso' })).toBeInvalid()
    expect(screen.getByText('Digite o nome do restaurante.')).toBeInTheDocument()
    expect(spy.requests).toHaveLength(0)
  })

  it('corrigir o e-mail volta ao formulário preenchido', async () => {
    await renderSignup()
    const user = await fill('rita@pizaria.com')
    await send(user)
    await user.click(await screen.findByRole('button', { name: 'Corrigir o e-mail' }))
    expect(screen.getByLabelText(/^E-mail/)).toHaveValue('rita@pizaria.com')
    expect(screen.getByLabelText(/Nome do restaurante/)).toHaveValue('Pizzaria do Bairro')
  })

  it.each([
    ['too_many_signups', 429, /Espere uma hora/],
    ['invalid_signup', 422, /Motivo do servidor/],
  ])('%s: explica no formulário', async (code, status, text) => {
    await renderSignup()
    spyOnTransport().intercept(() => ({ status, body: { type: 'billing_error', code, detail: 'motivo do servidor' } }))
    await send(await fill('rita@pizzaria.com'))
    expect(await screen.findByText(text)).toHaveAttribute('role', 'alert')
  })

  it('servidor com o cadastro desligado: explica em vez de mostrar erro', async () => {
    await renderSignup()
    getServerDb().billing.signup_enabled = false
    await send(await fill('rita@pizzaria.com'))
    expect(await screen.findByRole('heading', { name: 'O cadastro não está aberto' })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('os termos mudam enquanto se preenche: traz a versão nova e pede outro aceite, sem perder o resto', async () => {
    await renderSignup()
    getServerDb().billing.terms_version = '2027-01'
    const user = await fill('rita@pizzaria.com')
    await send(user)
    expect(await screen.findByText(/Os termos de uso mudaram enquanto você preenchia/)).toHaveAttribute('role', 'alert')
    expect(await screen.findByText(/versão 2027-01/)).toBeInTheDocument()
    const accepts = screen.getByRole('checkbox', { name: 'Li e aceito os termos de uso' })
    expect(accepts).not.toBeChecked()
    expect(screen.getByLabelText(/Nome do restaurante/)).toHaveValue('Pizzaria do Bairro')
    await user.click(accepts)
    await send(user)
    expect(await screen.findByRole('heading', { name: 'Confira seu e-mail' })).toBeInTheDocument()
  })
})

describe('disponibilidade do cadastro', () => {
  const closed = () => {
    getServerDb().billing.signup_enabled = false
  }
  /** O servidor não responde à pergunta; o resto segue. */
  const mute = () => {
    const spy = spyOnTransport()
    spy.intercept((r) => {
      if (r.url.endsWith('/signups/availability')) throw new TypeError('sem rede')
      return undefined
    })
    return spy
  }
  const link = () => screen.queryByRole('link', { name: 'Cadastre seu restaurante' })

  it('aberto, o login aponta para o cadastro', async () => {
    await renderPublic(<LoginPage />, '/login')
    await waitFor(() => expect(link()).toHaveAttribute('href', '/cadastro'))
  })

  it.each([
    ['fechado', closed],
    ['sem resposta', () => void mute()],
  ])('%s, o login não oferece o cadastro e continua entrando', async (_, before) => {
    await renderPage(<LoginPage />, { route: '/login', path: '/login', as: null, before, extraRoutes: [{ path: '/', element: <p>Área logada</p> }] })
    const user = userEvent.setup()
    await user.type(screen.getByLabelText(/^E-mail/), TEST_ACCOUNTS.manager)
    await user.type(screen.getByLabelText(/^Senha/), 'demo1234')
    expect(link()).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByText('Área logada')).toBeInTheDocument()
  })

  it('fechado, a tela de cadastro explica; sem resposta, deixa tentar de novo', async () => {
    const { unmount } = await renderPublic(<SignupPage />, '/cadastro', closed)
    expect(await screen.findByRole('heading', { name: 'O cadastro não está aberto' })).toBeInTheDocument()
    unmount()
    let spy: ReturnType<typeof mute> | undefined
    await renderPublic(<SignupPage />, '/cadastro', () => {
      spy = mute()
    })
    const retry = await screen.findByRole('button', { name: /Tentar/ })
    spy?.clearIntercept()
    await userEvent.click(retry)
    expect(await screen.findByLabelText(/Nome do restaurante/)).toBeInTheDocument()
  })
})

describe('TermsPage', () => {
  it('diz que o texto está pendente, com a versão', async () => {
    await renderPublic(<TermsPage />, '/termos')
    expect(screen.getByText('Texto pendente')).toBeInTheDocument()
    expect(await screen.findByText('Versão rascunho')).toBeInTheDocument()
  })
})

describe('ConfirmSignupPage', () => {
  /** Pede o cadastro e devolve o token do link que o e-mail levaria. */
  async function requestedToken(): Promise<string> {
    const { unmount } = await renderSignup()
    await send(await fill('rita@pizzaria.com'))
    await screen.findByRole('heading', { name: 'Confira seu e-mail' })
    unmount()
    const token = getServerDb().signups[0]?.token
    if (!token) throw new Error('nenhum cadastro pendente')
    return token
  }

  it('não confirma ao abrir; com o clique, segue para definir a senha e o dono entra no restaurante novo', async () => {
    const token = await requestedToken()
    // `renderPage` instala um mock novo: o cadastro pendente é levado para ele.
    const pending = getServerDb().signups
    await renderConfirm(`?token=${token}`)
    getServerDb().signups = pending
    const spy = spyOnTransport()
    expect(screen.getByRole('heading', { name: 'Confirme seu cadastro' })).toBeInTheDocument()
    expect(spy.requests).toHaveLength(0)

    await userEvent.click(screen.getByRole('button', { name: 'Confirmar cadastro' }))
    const where = await screen.findByText(/^em \/definir-senha\?token=/)
    const setupToken = new URLSearchParams(where.textContent?.split('?')[1]).get('token')
    await apiFetch('/auth/password', { method: 'POST', body: { token: setupToken, password: 'frase bem comprida' }, auth: false })
    await expect(
      apiFetch<TokenResponse>('/auth/login', { method: 'POST', body: { email: 'rita@pizzaria.com', password: 'frase bem comprida' }, auth: false }),
    ).resolves.toHaveProperty('access_token')
    expect(getServerDb().restaurants.map((r) => r.name)).toContain('Pizzaria do Bairro')
  })

  it('link usado, vencido ou sem token: explica os dois caminhos', async () => {
    const { unmount } = await renderConfirm('?token=velho')
    await userEvent.click(screen.getByRole('button', { name: 'Confirmar cadastro' }))
    expect(await screen.findByRole('heading', { name: 'Link inválido ou vencido' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Já confirmei, definir a senha' })).toHaveAttribute('href', '/esqueci-senha')
    expect(screen.getByRole('link', { name: 'Fazer o cadastro de novo' })).toHaveAttribute('href', '/cadastro')
    unmount()
    await renderConfirm()
    expect(screen.getByRole('heading', { name: 'Link inválido ou vencido' })).toBeInTheDocument()
  })

  it('sem rede, mostra o erro e deixa clicar de novo', async () => {
    await renderConfirm('?token=abc')
    spyOnTransport().intercept(() => {
      throw new TypeError('sem rede')
    })
    const button = screen.getByRole('button', { name: 'Confirmar cadastro' })
    await userEvent.click(button)
    expect(within(await screen.findByRole('main')).getByRole('alert')).toHaveTextContent(/Não foi possível conectar/)
    await waitFor(() => expect(button).toBeEnabled())
  })

  it('servidor com o cadastro desligado: explica', async () => {
    await renderConfirm('?token=abc')
    getServerDb().billing.signup_enabled = false
    await userEvent.click(screen.getByRole('button', { name: 'Confirmar cadastro' }))
    expect(await screen.findByRole('heading', { name: 'O cadastro não está aberto' })).toBeInTheDocument()
  })
})
