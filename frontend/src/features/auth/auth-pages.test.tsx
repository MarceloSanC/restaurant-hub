import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { TokenResponse } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { registerDemoAccounts } from '@/shared/config/demo'
import { toast } from '@/shared/ui/misc'
import { readStoredSession, spyOnTransport } from '@/test/helpers'
import { IDS, installMock, loginAs, Providers, renderPage, TEST_ACCOUNTS, type TestAccount } from '@/test/render'
import { AuthLayout } from './AuthLayout'
import { ForgotPasswordPage } from './ForgotPasswordPage'
import { LoginPage } from './LoginPage'
import { SetPasswordPage } from './SetPasswordPage'

interface OutboxMail {
  to: string
  link: string | null
}

const outbox = () => apiFetch<OutboxMail[]>('/__mock/outbox', { auth: false })
const login = (email: string, password: string) =>
  apiFetch<TokenResponse>('/auth/login', { method: 'POST', body: { email, password }, auth: false })

/** Pede uma redefinição no mock e devolve o token do link enviado. */
async function issueResetToken(email: string): Promise<string> {
  await apiFetch('/auth/password-reset-requests', { method: 'POST', body: { email }, auth: false })
  const [mail] = await outbox()
  return new URL(mail?.link ?? '').searchParams.get('token') ?? ''
}

function Where({ label }: { label: string }) {
  const location = useLocation()
  return (
    <p>
      {label} | {location.pathname} | {JSON.stringify(location.state)}
    </p>
  )
}

const failNetwork = (path: string) => {
  const spy = spyOnTransport()
  spy.intercept((request) => {
    if (request.url.endsWith(path)) throw new TypeError('Failed to fetch')
    return undefined
  })
  return spy
}

afterEach(() => {
  registerDemoAccounts([], '')
  vi.restoreAllMocks()
  setTransport(fetchTransport)
})

describe('AuthLayout', () => {
  it('moldura das telas públicas: um h1, a marca, o título da aba e o rodapé', async () => {
    await renderPage(
      <AuthLayout title="Entrar" description="Acesse sua conta." footer={<p>rodapé</p>}>
        <p>conteúdo</p>
      </AuthLayout>,
      { as: null },
    )
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    expect(screen.getByRole('heading', { level: 1, name: 'Entrar' })).toBeInTheDocument()
    expect(screen.getByRole('main')).toHaveTextContent('Restaurant Hub')
    expect(screen.getByText('Acesse sua conta.')).toBeInTheDocument()
    expect(screen.getByText('conteúdo')).toBeInTheDocument()
    expect(screen.getByText('rodapé')).toBeInTheDocument()
    expect(document.title).toBe('Entrar · Restaurant Hub')
  })
})

describe('LoginPage', () => {
  const renderLogin = () =>
    renderPage(<LoginPage />, {
      route: '/login',
      path: '/login',
      as: null,
      extraRoutes: [
        { path: '/', element: <Where label="início" /> },
        { path: '/esqueci-senha', element: <Where label="esqueci" /> },
      ],
    })

  it('campos rotulados, obrigatórios e com autocomplete de credencial', async () => {
    await renderLogin()
    const email = screen.getByLabelText(/e-mail/i)
    const password = screen.getByLabelText(/senha/i)
    expect(email).toHaveAttribute('type', 'email')
    expect(email).toHaveAttribute('autocomplete', 'username')
    expect(email).toBeRequired()
    expect(password).toHaveAttribute('type', 'password')
    expect(password).toHaveAttribute('autocomplete', 'current-password')
    expect(email).toHaveFocus()
  })

  it('valida no cliente: e-mail e senha obrigatórios, sem chamar o servidor', async () => {
    await renderLogin()
    const spy = spyOnTransport()
    await userEvent.setup().click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByText('Informe o e-mail.')).toBeInTheDocument()
    expect(screen.getByText('Informe a senha.')).toBeInTheDocument()
    expect(screen.getByLabelText(/e-mail/i)).toBeInvalid()
    expect(screen.getByLabelText(/senha/i)).toBeInvalid()
    expect(spy.requests).toHaveLength(0)
  })

  it('aceita a senha que a conta já tem, mesmo fora da política atual (a política vale só ao DEFINIR senha)', async () => {
    await renderLogin()
    const user = userEvent.setup()
    await user.type(screen.getByLabelText(/e-mail/i), `  ${TEST_ACCOUNTS.owner.toUpperCase()}  `)
    await user.type(screen.getByLabelText(/senha/i), 'demo1234')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByText(/^início \| \//)).toBeInTheDocument()
    expect(readStoredSession()?.accessToken).toEqual(expect.any(String))
  })

  it('conta pendente recebe a mesma mensagem de credencial inválida, com a dica do convite', async () => {
    await renderLogin()
    const user = userEvent.setup()
    await user.type(screen.getByLabelText(/e-mail/i), 'novo.gerente@bellavista.dev')
    await user.type(screen.getByLabelText(/senha/i), 'qualquer-senha')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('E-mail ou senha incorretos.')
    expect(alert).toHaveTextContent(/defina sua senha pelo link do e-mail/)
    expect(readStoredSession()).toBeNull()
  })

  it('falha de rede vira mensagem acionável, e o formulário continua utilizável', async () => {
    await renderLogin()
    const spy = failNetwork('/auth/login')
    const user = userEvent.setup()
    await user.type(screen.getByLabelText(/e-mail/i), TEST_ACCOUNTS.owner)
    await user.type(screen.getByLabelText(/senha/i), 'demo1234')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/não foi possível conectar à API/i)
    spy.clearIntercept()
    await user.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByText(/^início \| \//)).toBeInTheDocument()
  })

  it.each<[number | undefined, string]>([
    [42, 'Espere 42 segundos antes da próxima, mesmo com a senha certa.'],
    [1, 'Espere 1 segundo antes'],
    [undefined, 'Espere um minuto antes'],
  ])('tentativas demais, com espera de %s: diz quanto esperar, e não que a senha está errada', async (retryAfter, text) => {
    await renderLogin()
    spyOnTransport().intercept(() => ({ status: 429, body: { detail: 'muitas tentativas', type: 'identity_error' }, retryAfter }))
    const user = userEvent.setup()
    await user.type(screen.getByLabelText(/e-mail/i), TEST_ACCOUNTS.owner)
    await user.type(screen.getByLabelText(/senha/i), 'demo1234')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(text)
  })

  it('link para "esqueci minha senha"', async () => {
    await renderLogin()
    await userEvent.setup().click(screen.getByRole('link', { name: 'Esqueci minha senha' }))
    expect(await screen.findByText(/^esqueci \| \/esqueci-senha/)).toBeInTheDocument()
  })

  it('sem contas de demonstração registradas (modo live), a seção nem aparece', async () => {
    await renderLogin()
    expect(screen.queryByRole('region', { name: 'Contas de demonstração' })).toBeNull()
  })

  it('modo demonstração: lista as contas e entra com um clique', async () => {
    registerDemoAccounts(
      [
        { email: TEST_ACCOUNTS.owner, role: 'owner', label: 'Dono' },
        { email: TEST_ACCOUNTS.employee, role: 'employee', label: 'Funcionária (Ana)' },
      ],
      'demo1234',
    )
    await renderLogin()
    const demo = screen.getByRole('region', { name: 'Contas de demonstração' })
    expect(demo).toHaveTextContent('demo1234')
    expect(within(demo).getAllByRole('button')).toHaveLength(2)
    await userEvent.setup().click(within(demo).getByRole('button', { name: /Funcionária \(Ana\)/ }))
    expect(await screen.findByText(/^início \| \//)).toBeInTheDocument()
    expect(JSON.parse(atob(readStoredSession()?.accessToken.split('.')[1] ?? '')) as { sub: string }).toMatchObject({ sub: IDS.users.employee })
  })
})

describe('ForgotPasswordPage', () => {
  const renderForgot = () =>
    renderPage(<ForgotPasswordPage />, {
      route: '/esqueci-senha',
      path: '/esqueci-senha',
      as: null,
      extraRoutes: [{ path: '/login', element: <Where label="login" /> }],
    })

  async function submit(email: string) {
    const user = userEvent.setup()
    await user.type(screen.getByRole('textbox', { name: 'E-mail da conta' }), email)
    await user.click(screen.getByRole('button', { name: 'Enviar link' }))
  }

  it('conta existente: mostra a confirmação e o servidor envia o link', async () => {
    await renderForgot()
    await submit(TEST_ACCOUNTS.manager)
    const note = await screen.findByRole('note')
    expect(note).toHaveTextContent('Verifique seu e-mail')
    expect(note).toHaveTextContent(`Se existir uma conta para ${TEST_ACCOUNTS.manager}, o link chega em instantes. Ele vale 30 minutos.`)
    expect((await outbox()).map((m) => m.to)).toEqual([TEST_ACCOUNTS.manager])
  })

  it('pedidos demais: manda olhar o e-mail e diz quanto esperar', async () => {
    await renderForgot()
    spyOnTransport().intercept(() => ({ status: 429, body: { detail: 'muitas tentativas', type: 'identity_error' }, retryAfter: 30 }))
    await submit(TEST_ACCOUNTS.manager)
    expect(await screen.findByRole('alert')).toHaveTextContent('Veja se o link já chegou por e-mail; se não, espere 30 segundos e peça de novo.')
  })

  it('conta INEXISTENTE: exatamente a mesma confirmação (não revela se o e-mail tem cadastro)', async () => {
    await renderForgot()
    await submit('ninguem@bellavista.dev')
    const note = await screen.findByRole('note')
    expect(note).toHaveTextContent('Verifique seu e-mail')
    expect(note).toHaveTextContent('Se existir uma conta para ninguem@bellavista.dev, o link chega em instantes. Ele vale 30 minutos.')
    expect(screen.queryByRole('alert')).toBeNull()
    expect(await outbox()).toEqual([])
  })

  it('as duas confirmações têm a mesma estrutura — só muda o e-mail digitado', async () => {
    const structure = async (email: string) => {
      const { unmount } = await renderForgot()
      await submit(email)
      const text = (await screen.findByRole('note')).textContent ?? ''
      const buttons = screen.getAllByRole('link').map((l) => l.textContent)
      unmount()
      return { text: text.replace(email, '<email>'), buttons }
    }
    expect(await structure(TEST_ACCOUNTS.manager)).toEqual(await structure('ninguem@bellavista.dev'))
  })

  it('depois da confirmação, oferece voltar ao login', async () => {
    await renderForgot()
    await submit(TEST_ACCOUNTS.manager)
    await userEvent.setup().click(await screen.findByRole('link', { name: 'Voltar para o login' }))
    expect(await screen.findByText(/^login \| \/login/)).toBeInTheDocument()
  })

  it('valida o e-mail no cliente, sem chamar o servidor', async () => {
    await renderForgot()
    const spy = spyOnTransport()
    await submit('sem-arroba')
    expect(await screen.findByText(/informe um e-mail válido/i)).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: 'E-mail da conta' })).toBeInvalid()
    expect(spy.requests).toHaveLength(0)
    expect(screen.queryByRole('note')).toBeNull()
  })

  it('falha de rede aparece no formulário (não finge que enviou)', async () => {
    await renderForgot()
    failNetwork('/auth/password-reset-requests')
    await submit(TEST_ACCOUNTS.manager)
    expect(await screen.findByRole('alert')).toHaveTextContent(/não foi possível conectar à API/i)
    expect(screen.queryByRole('note')).toBeNull()
  })

  it('envia o e-mail sem os espaços das pontas', async () => {
    await renderForgot()
    const spy = spyOnTransport()
    await submit(`  ${TEST_ACCOUNTS.manager}  `)
    await screen.findByRole('note')
    expect(spy.to('/auth/password-reset-requests', 'POST')[0]?.body).toEqual({ email: TEST_ACCOUNTS.manager })
  })
})

describe('LoginPage — destino guardado', () => {
  it('volta para a página que pediu o login (state.from), com a query', async () => {
    installMock()
    render(
      <Providers>
        <MemoryRouter initialEntries={[{ pathname: '/login', state: { from: '/funcoes?aba=2' } }]}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="*" element={<Where label="destino" />} />
          </Routes>
        </MemoryRouter>
      </Providers>,
    )
    const user = userEvent.setup()
    await user.type(screen.getByLabelText(/e-mail/i), TEST_ACCOUNTS.manager)
    await user.type(screen.getByLabelText(/senha/i), 'demo1234')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByText(/^destino \| \/funcoes \|/)).toBeInTheDocument()
  })
})

describe('SetPasswordPage', () => {
  const NEW_PASSWORD = 'frase longa de lembrar 2026'

  /** Monta a página no mock JÁ instalado, para o token do link ser o do banco em uso. */
  async function mountSetPassword(options: { token?: string; search?: string; as?: TestAccount | null } = {}) {
    installMock()
    if (options.as) await loginAs(options.as)
    const token = options.token ?? (await issueResetToken(TEST_ACCOUNTS.manager))
    const search = options.search ?? `?token=${token}`
    render(
      <Providers>
        <MemoryRouter initialEntries={[`/definir-senha${search}`]}>
          <Routes>
            <Route path="/definir-senha" element={<SetPasswordPage />} />
            <Route path="/login" element={<Where label="login" />} />
            <Route path="/esqueci-senha" element={<Where label="esqueci" />} />
          </Routes>
        </MemoryRouter>
      </Providers>,
    )
    return { token, user: userEvent.setup() }
  }

  async function fill(user: ReturnType<typeof userEvent.setup>, password: string, confirm = password) {
    await user.type(screen.getByLabelText(/^Nova senha/), password)
    await user.type(screen.getByLabelText(/^Repita a senha/), confirm)
    await user.click(screen.getByRole('button', { name: 'Definir senha' }))
  }

  it.each(['', '?token=', '?outro=1'])('sem token na URL (%j): estado de link inválido, sem formulário', async (search) => {
    await mountSetPassword({ token: '', search })
    expect(screen.getByRole('heading', { level: 1, name: 'Link inválido ou expirado' })).toBeInTheDocument()
    expect(screen.getByRole('note')).toHaveTextContent('Este link não pode mais ser usado')
    expect(screen.queryByLabelText(/^Nova senha/)).toBeNull()
    expect(screen.getByRole('link', { name: 'Pedir um link novo' })).toHaveAttribute('href', '/esqueci-senha')
    expect(screen.getByRole('link', { name: 'Voltar para o login' })).toHaveAttribute('href', '/login')
  })

  it('com token: formulário de senha nova com confirmação, campos "new-password"', async () => {
    await mountSetPassword()
    expect(screen.getByRole('heading', { level: 1, name: 'Defina sua senha' })).toBeInTheDocument()
    const password = screen.getByLabelText(/^Nova senha/)
    const confirm = screen.getByLabelText(/^Repita a senha/)
    for (const field of [password, confirm]) {
      expect(field).toHaveAttribute('type', 'password')
      expect(field).toHaveAttribute('autocomplete', 'new-password')
      expect(field).toBeRequired()
    }
    expect(password).toHaveFocus()
  })

  it('confirmação diferente é barrada no cliente, sem chamar o servidor', async () => {
    const { user } = await mountSetPassword()
    const spy = spyOnTransport()
    await fill(user, NEW_PASSWORD, `${NEW_PASSWORD}!`)
    expect(await screen.findByText('As senhas não conferem.')).toBeInTheDocument()
    expect(screen.getByLabelText(/^Repita a senha/)).toBeInvalid()
    expect(spy.requests).toHaveLength(0)
  })

  it('sucesso: define a senha, avisa e leva ao LOGIN (não autentica)', async () => {
    const success = vi.spyOn(toast, 'success')
    const { token, user } = await mountSetPassword()
    const spy = spyOnTransport()
    await fill(user, NEW_PASSWORD)

    expect(await screen.findByText(/^login \| \/login/)).toBeInTheDocument()
    expect(spy.to('/auth/password', 'POST')[0]?.body).toEqual({ token, password: NEW_PASSWORD })
    expect(success).toHaveBeenCalledWith('Senha definida. Entre com a nova senha.')
    expect(readStoredSession()).toBeNull()
    await expect(login(TEST_ACCOUNTS.manager, NEW_PASSWORD)).resolves.toMatchObject({ token_type: 'bearer' })
    await expect(login(TEST_ACCOUNTS.manager, 'demo1234')).rejects.toMatchObject({ status: 401 })
  })

  it('token que o servidor recusa (401): troca para o estado de link inválido', async () => {
    const { user } = await mountSetPassword({ token: 'token-inventado' })
    await fill(user, NEW_PASSWORD)
    expect(await screen.findByRole('heading', { level: 1, name: 'Link inválido ou expirado' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Pedir um link novo' })).toBeInTheDocument()
    expect(screen.queryByLabelText(/^Nova senha/)).toBeNull()
  })

  it('link já usado (segunda tentativa com o mesmo token): estado de link inválido', async () => {
    const { token, user } = await mountSetPassword()
    await apiFetch('/auth/password', { method: 'POST', body: { token, password: 'usada em outra aba 123' }, auth: false })
    await fill(user, NEW_PASSWORD)
    expect(await screen.findByRole('heading', { level: 1, name: 'Link inválido ou expirado' })).toBeInTheDocument()
    await expect(login(TEST_ACCOUNTS.manager, NEW_PASSWORD)).rejects.toMatchObject({ status: 401 })
  })

  it('falha de rede aparece no formulário e mantém o link utilizável', async () => {
    const { user } = await mountSetPassword()
    const spy = failNetwork('/auth/password')
    await fill(user, NEW_PASSWORD)
    expect(await screen.findByRole('alert')).toHaveTextContent(/não foi possível conectar à API/i)
    expect(screen.getByRole('heading', { level: 1, name: 'Defina sua senha' })).toBeInTheDocument()
    spy.clearIntercept()
    await user.click(screen.getByRole('button', { name: 'Definir senha' }))
    expect(await screen.findByText(/^login \| \/login/)).toBeInTheDocument()
  })

  it('logado: depois de definir a senha a sessão local é encerrada (o servidor revogou todas)', async () => {
    const { user } = await mountSetPassword({ as: 'manager' })
    expect(readStoredSession()).not.toBeNull()
    await fill(user, NEW_PASSWORD)
    expect(await screen.findByText(/^login \| \/login/)).toBeInTheDocument()
    await waitFor(() => expect(readStoredSession()).toBeNull())
  })

  it('o medidor de força aparece ao digitar e é anunciado', async () => {
    const { user } = await mountSetPassword()
    expect(screen.queryByText(/^Força:/)).toBeNull()
    await user.type(screen.getByLabelText(/^Nova senha/), 'abc')
    expect(screen.getByText('Força: Fraca')).toBeInTheDocument()
    expect(screen.getByText('Força: Fraca').parentElement).toHaveAttribute('aria-live', 'polite')
  })
})
