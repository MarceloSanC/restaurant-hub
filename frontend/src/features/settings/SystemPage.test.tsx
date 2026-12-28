import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { PLANNED } from '@/shared/api/planned'
import { getTransport, setTransport } from '@/shared/api/transport'
import { renderPage, type TestAccount } from '@/test/render'
import { authApi } from '@/entities/session'
import { appPath } from './api'
import { SystemPage } from './SystemPage'

// `env` mutável: cada teste escolhe o modo.
const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'mock' as 'mock' | 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

beforeEach(() => {
  envState.env.apiMode = 'mock'
})

const render = (as: TestAccount = 'owner') =>
  renderPage(<SystemPage />, {
    route: '/configuracoes/sistema',
    path: '/configuracoes/sistema',
    as,
    extraRoutes: [
      { path: '/login', element: <p>Tela de login</p> },
      { path: '/definir-senha', element: <p>Tela de definir senha</p> },
    ],
  })

describe('SystemPage (modo demonstração)', () => {
  it('mostra o modo, o endereço da API e a matriz gerada de PLANNED', async () => {
    await render()
    expect(await screen.findByText('Demonstração')).toBeInTheDocument()
    expect(screen.getByText('http://localhost:8000/api/v1')).toBeInTheDocument()

    const rows = within(screen.getByRole('table')).getAllByRole('row')
    expect(rows).toHaveLength(Object.keys(PLANNED).length + 1)
    const health = screen.getByText(PLANNED.health.title).closest('tr') as HTMLElement
    expect(within(health).getByText('Stage 6.3')).toBeInTheDocument()
    expect(within(health).getByText('Prévia com dados de exemplo')).toBeInTheDocument()
    const gap = screen.getByText(PLANNED.restaurantList.title).closest('tr') as HTMLElement
    expect(within(gap).getByText('Lacuna — sem Stage')).toBeInTheDocument()
    expect(screen.getByText(/recursos previstos: \d+ com stage definida/i)).toBeInTheDocument()
  })

  it('verifica o servidor sob demanda', async () => {
    await render()
    const user = userEvent.setup()
    expect(screen.queryByText('Servidor respondendo')).not.toBeInTheDocument()
    await user.click(await screen.findByRole('button', { name: 'Verificar o servidor' }))
    expect(await screen.findByText('Servidor respondendo')).toBeInTheDocument()
    expect(screen.getByText(/versão mock · banco de dados disponível/i)).toBeInTheDocument()
  })

  it('mostra falha de rede na verificação do servidor', async () => {
    await render()
    const user = userEvent.setup()
    const real = getTransport()
    setTransport(async (request) => (request.url.endsWith('/health') ? { status: 0, body: null } : real(request)))
    await user.click(await screen.findByRole('button', { name: 'Verificar o servidor' }))
    expect(await screen.findByText('O servidor não respondeu')).toBeInTheDocument()
  })

  it('lista a caixa de saída simulada com o link de definir senha', async () => {
    await render('manager')
    const user = userEvent.setup()
    expect(await screen.findByText('Nenhum e-mail enviado ainda')).toBeInTheDocument()

    await authApi.requestPasswordReset({ email: 'ana@bellavista.dev' })
    await user.click(screen.getByRole('button', { name: 'Atualizar' }))
    expect(await screen.findByText('Redefinição de senha')).toBeInTheDocument()
    expect(screen.getByText('Para: ana@bellavista.dev')).toBeInTheDocument()
    const link = screen.getByRole('link', { name: 'Abrir o link de definir senha de ana@bellavista.dev' })
    expect(link.getAttribute('href')).toMatch(/^\/definir-senha\?token=[0-9a-f]{32}$/)
    await user.click(link)
    expect(await screen.findByText('Tela de definir senha')).toBeInTheDocument()
  })

  it('restaura os dados de demonstração e encerra a sessão', async () => {
    await render()
    const user = userEvent.setup()
    await authApi.requestPasswordReset({ email: 'ana@bellavista.dev' })
    await user.click(await screen.findByRole('button', { name: 'Restaurar dados de demonstração' }))
    const confirm = await screen.findByRole('alertdialog')
    expect(within(confirm).getByText(/você sai da conta e entra de novo/i)).toBeInTheDocument()
    await user.click(within(confirm).getByRole('button', { name: 'Restaurar dados' }))
    expect(await screen.findByText('Tela de login')).toBeInTheDocument()
    expect(window.localStorage.getItem('rh:session')).toBeNull()
    // A semente voltou: a caixa de saída está vazia de novo.
    const outbox = (await getTransport()({ method: 'GET', url: '/api/v1/__mock/outbox', headers: {}, body: undefined })).body
    expect(outbox).toEqual([])
  })

  it('mostra o erro dentro do diálogo quando a restauração falha', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Restaurar dados de demonstração' }))
    const confirm = await screen.findByRole('alertdialog')
    const real = getTransport()
    setTransport(async (request) => (request.url.endsWith('/__mock/reset') ? { status: 500, body: 'Internal Server Error' } : real(request)))
    await user.click(within(confirm).getByRole('button', { name: 'Restaurar dados' }))
    expect(await within(confirm).findByRole('alert')).toHaveTextContent(/erro interno no servidor/i)
    expect(window.localStorage.getItem('rh:session')).not.toBeNull()
  })
})

describe('SystemPage (modo live)', () => {
  beforeEach(() => {
    envState.env.apiMode = 'live'
  })

  it('não oferece as ferramentas de demonstração e marca os recursos como em desenvolvimento', async () => {
    await render('employee')
    const user = userEvent.setup()
    expect(await screen.findByText('API real')).toBeInTheDocument()
    expect(screen.queryByText('Ferramentas de demonstração')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Restaurar dados de demonstração' })).not.toBeInTheDocument()
    expect(screen.getAllByText('Em desenvolvimento')).toHaveLength(Object.keys(PLANNED).length)
    expect(screen.queryByText('Prévia com dados de exemplo')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Verificar o servidor' }))
    await waitFor(() => expect(screen.getByText('Verificação do servidor em desenvolvimento')).toBeInTheDocument())
    expect(screen.getByText(/chega com a stage 6\.3 do backend/i)).toBeInTheDocument()
  })
})

describe('appPath', () => {
  it('reduz o link absoluto do e-mail ao caminho da SPA', () => {
    expect(appPath('http://localhost:5173/definir-senha?token=abc')).toBe('/definir-senha?token=abc')
    expect(appPath('/definir-senha?token=abc')).toBe('/definir-senha?token=abc')
  })
})
