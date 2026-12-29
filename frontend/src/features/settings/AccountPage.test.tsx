import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/shared/api/errors'
import { getTransport, setTransport } from '@/shared/api/transport'
import { workspaceApi } from '@/entities/workspace'
import { getDb } from '@/test/helpers'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { AccountPage } from './AccountPage'
import { systemApi } from './api'

// `env` mutável: cada teste escolhe o modo.
const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'mock' as 'mock' | 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

beforeEach(() => {
  envState.env.apiMode = 'mock'
})

afterEach(() => {
  vi.restoreAllMocks()
})

const render = (as: TestAccount = 'owner') =>
  renderPage(<AccountPage />, {
    route: '/configuracoes/conta',
    path: '/configuracoes/conta',
    as,
    extraRoutes: [{ path: '/login', element: <p>Tela de login</p> }],
  })

describe('AccountPage (modo demonstração)', () => {
  it('mostra e-mail, papel com descrição, restaurante, unidades e validade da sessão', async () => {
    await render()
    expect(await screen.findByText('dono@bellavista.dev', { selector: 'span' })).toBeInTheDocument()
    expect(screen.getByText('Dono')).toBeInTheDocument()
    expect(screen.getByText(/acesso total ao restaurante/i)).toBeInTheDocument()
    expect(screen.getByText('Cantina Bella Vista')).toBeInTheDocument()
    expect(screen.getByText('Todas as do restaurante: Centro, Shopping Norte')).toBeInTheDocument()
    expect(screen.getByText(/válida até \d{2}\/\d{2}\/\d{4} às \d{2}:\d{2}/i)).toBeInTheDocument()
    expect(screen.getByText(/ainda não há “sair de todos os dispositivos”/i)).toBeInTheDocument()
  })

  it('lista só as unidades do gerente e nada de restaurante para o admin da plataforma', async () => {
    const view = await render('manager')
    expect(await screen.findByText('gerente@bellavista.dev', { selector: 'span' })).toBeInTheDocument()
    expect(screen.getByText('Centro')).toBeInTheDocument()
    expect(screen.queryByText(/shopping norte/i)).not.toBeInTheDocument()
    view.unmount()
    window.localStorage.clear()

    await render('admin')
    expect(await screen.findByText('admin@restauranthub.dev', { selector: 'span' })).toBeInTheDocument()
    expect(screen.getByText(/a administração da plataforma não pertence a um restaurante/i)).toBeInTheDocument()
    expect(screen.queryByText('Unidades visíveis')).not.toBeInTheDocument()
    expect(screen.getByText(/Os restaurantes não o veem/)).toBeInTheDocument()
  })

  it('a pessoa troca o próprio nome, e em branco o apaga', async () => {
    await render('employee')
    const user = userEvent.setup()
    const field = await screen.findByLabelText('Nome (opcional)')
    expect(field).toHaveValue('Ana Souza')
    const nameNow = () => getDb().users.find((account) => account.id === IDS.users.employee)?.name
    await user.clear(field)
    await user.type(field, ' Ana S. ')
    await user.click(screen.getByRole('button', { name: 'Salvar nome' }))
    await waitFor(() => expect(nameNow()).toBe('Ana S.'))
    await waitFor(() => expect(field).toHaveValue('Ana S.'))
    await user.clear(field)
    await user.click(screen.getByRole('button', { name: 'Salvar nome' }))
    await waitFor(() => expect(nameNow()).toBeNull())
  })

  it('o nome que não gravou continua no campo, com o motivo', async () => {
    await render('manager')
    const user = userEvent.setup()
    const field = await screen.findByLabelText('Nome (opcional)')
    const real = getTransport()
    setTransport(async (request) => (request.url.endsWith('/me/name') ? { status: 0, body: null } : real(request)))
    await user.type(field, ' Filho')
    await user.click(screen.getByRole('button', { name: 'Salvar nome' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/não foi possível conectar à api/i)
    expect(field).toHaveValue('Rafael Torres Filho')
  })

  it('envia o link de redefinição para o próprio e-mail', async () => {
    await render('manager')
    const user = userEvent.setup()
    await screen.findByText('gerente@bellavista.dev', { selector: 'span' })
    await user.click(screen.getByRole('button', { name: 'Redefinir minha senha' }))
    expect(await screen.findByText('Verifique seu e-mail')).toBeInTheDocument()
    expect(screen.getByText(/todas as suas sessões são encerradas/i)).toBeInTheDocument()
    const outbox = await systemApi.demoOutbox()
    expect(outbox[0]).toMatchObject({ to: 'gerente@bellavista.dev', subject: 'Redefinição de senha' })
  })

  it('mostra o erro quando o pedido de redefinição falha', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByText('dono@bellavista.dev', { selector: 'span' })
    const real = getTransport()
    setTransport(async (request) => (request.url.endsWith('/auth/password-reset-requests') ? { status: 0, body: null } : real(request)))
    await user.click(screen.getByRole('button', { name: 'Redefinir minha senha' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/não foi possível conectar à api/i)
  })

  it('sai da conta e vai para o login', async () => {
    await render('employee')
    const user = userEvent.setup()
    await screen.findByText('ana@bellavista.dev', { selector: 'span' })
    await user.click(screen.getByRole('button', { name: 'Sair' }))
    expect(await screen.findByText('Tela de login')).toBeInTheDocument()
    expect(window.localStorage.getItem('rh:session')).toBeNull()
  })
})

describe('AccountPage (modo live — GET /me real)', () => {
  beforeEach(() => {
    envState.env.apiMode = 'live'
  })

  it('gerente: e-mail, restaurante e só as unidades em que atua', async () => {
    await render('manager')
    expect(await screen.findByText('gerente@bellavista.dev', { selector: 'span' })).toBeInTheDocument()
    expect(screen.getByText('Gerente')).toBeInTheDocument()
    expect(screen.getByText('Cantina Bella Vista')).toBeInTheDocument()
    expect(screen.getByText('Centro')).toBeInTheDocument()
    expect(screen.queryByText(/Shopping Norte/)).not.toBeInTheDocument()
    expect(screen.queryByText(/neste navegador/i)).not.toBeInTheDocument()
  })

  it('se a conta não carrega, mostra o erro e pede o e-mail para redefinir a senha', async () => {
    vi.spyOn(workspaceApi, 'me').mockRejectedValue(new ApiError({ status: 500, type: 'unknown' }))
    await render('manager')
    const user = userEvent.setup()
    expect(await screen.findByText(/não foi possível carregar os dados da sua conta/i)).toBeInTheDocument()
    await user.type(screen.getByLabelText(/e-mail da sua conta/i), 'gerente@bellavista.dev')
    await user.click(screen.getByRole('button', { name: 'Redefinir minha senha' }))
    expect(await screen.findByText('Verifique seu e-mail')).toBeInTheDocument()
    await waitFor(async () => expect((await systemApi.demoOutbox())[0]?.to).toBe('gerente@bellavista.dev'))
  })
})
