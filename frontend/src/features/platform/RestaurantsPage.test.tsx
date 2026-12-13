import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { getTransport, setTransport, type TransportRequest } from '@/shared/api/transport'
import { IDS, renderPage } from '@/test/render'
import { RestaurantsPage } from './RestaurantsPage'
import { withOwner } from './session-restaurants'

// `env` mutável: cada teste escolhe o modo (o mock real continua servindo as rotas REAIS).
const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'mock' as 'mock' | 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

beforeEach(() => {
  envState.env.apiMode = 'mock'
})
afterEach(() => {
  window.sessionStorage.clear()
})

/** Simula o 500 `internal_error` do backend: a operação GRAVA, mas o e-mail não sai. */
function failInviteEmail(match: (request: TransportRequest) => boolean): void {
  const real = getTransport()
  setTransport(async (request) => {
    if (!match(request)) return real(request)
    await real(request)
    return { status: 500, body: { detail: 'erro interno', type: 'internal_error' } }
  })
}

const render = (as: 'admin' | 'owner' = 'admin') =>
  renderPage(<RestaurantsPage />, { route: '/plataforma/restaurantes', path: '/plataforma/restaurantes', as })

async function provision(user: ReturnType<typeof userEvent.setup>, name: string, email: string) {
  await user.click(screen.getByRole('button', { name: 'Novo restaurante' }))
  const dialog = await screen.findByRole('dialog')
  await user.type(within(dialog).getByLabelText(/nome do restaurante/i), name)
  await user.type(within(dialog).getByLabelText(/e-mail do dono/i), email)
  await user.click(within(dialog).getByRole('button', { name: 'Provisionar restaurante' }))
}

describe('RestaurantsPage (modo demonstração)', () => {
  it('lista os restaurantes com donos, estado da conta e unidades', async () => {
    await render()
    expect(await screen.findByText('Cantina Bella Vista')).toBeInTheDocument()
    expect(screen.getByText('dono@bellavista.dev')).toBeInTheDocument()
    expect(screen.getByText('Ativo')).toBeInTheDocument()
    expect(screen.getByText('2 unidades')).toBeInTheDocument()
    expect(screen.getByText(/prévia com dados de demonstração/i)).toBeInTheDocument()
  })

  it('provisiona restaurante com o primeiro dono convidado (sem senha)', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByText('Cantina Bella Vista')
    await provision(user, 'Pizzaria Nova', 'Dona@PizzariaNova.com')
    const row = (await screen.findByText('Pizzaria Nova')).closest('tr') as HTMLElement
    expect(within(row).getByText('dona@pizzarianova.com')).toBeInTheDocument()
    expect(within(row).getByText('Convite pendente')).toBeInTheDocument()
    expect(within(row).getByText('0 unidades')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('valida nome e e-mail no cliente', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Novo restaurante' }))
    await user.click(screen.getByRole('button', { name: 'Provisionar restaurante' }))
    expect(await screen.findByText('Informe o nome do restaurante.')).toBeInTheDocument()
    expect(screen.getByText('Informe o e-mail.')).toBeInTheDocument()
  })

  it('explica o 409 de e-mail já registrado e aponta o “esqueci minha senha”', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByText('Cantina Bella Vista')
    await provision(user, 'Outra Cantina', 'dono@bellavista.dev')
    expect(await screen.findByText(/este e-mail já tem conta/i)).toHaveTextContent(/esqueci minha senha/i)
    expect(screen.queryByText('Outra Cantina')).not.toBeInTheDocument()
  })

  it('avisa que restaurante e dono foram gravados quando o e-mail do convite falha (500)', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByText('Cantina Bella Vista')
    failInviteEmail((request) => request.method === 'POST' && request.url.endsWith('/restaurants'))
    await provision(user, 'Bistrô Sem Email', 'dono@bistro.com')
    const dialog = await screen.findByRole('dialog')
    expect(await within(dialog).findByText(/gravado, mas o convite não foi enviado/i)).toBeInTheDocument()
    expect(within(dialog).getByText(/criaria um segundo restaurante/i)).toBeInTheDocument()
    expect(within(dialog).getByText(/esqueci minha senha/i)).toBeInTheDocument()
    // Dois "Fechar": o do rodapé e o X do diálogo — qualquer um serve.
    await user.click(within(dialog).getAllByRole('button', { name: 'Fechar' })[0] as HTMLElement)
    expect(await screen.findByText('Bistrô Sem Email')).toBeInTheDocument()
  })

  it('convida mais um dono e corrige o e-mail do convite pendente', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Convidar dono para Cantina Bella Vista' }))
    let dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText(/e-mail do novo dono/i), 'socia@bellavsta.dev')
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    expect(await screen.findByText('socia@bellavsta.dev')).toBeInTheDocument()
    expect(screen.getByText('Convite pendente')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Corrigir e-mail de socia@bellavsta.dev' }))
    dialog = await screen.findByRole('dialog')
    const field = within(dialog).getByLabelText(/e-mail correto/i)
    await user.clear(field)
    await user.type(field, 'socia@bellavista.dev')
    await user.click(within(dialog).getByRole('button', { name: 'Corrigir e reenviar convite' }))
    expect(await screen.findByText('socia@bellavista.dev')).toBeInTheDocument()
    expect(screen.queryByText('socia@bellavsta.dev')).not.toBeInTheDocument()
  })

  it('mostra o conflito do servidor ao corrigir para um e-mail já registrado', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByText('Cantina Bella Vista')
    await provision(user, 'Pizzaria Nova', 'dona@pizzarianova.com')
    await user.click(await screen.findByRole('button', { name: 'Corrigir e-mail de dona@pizzarianova.com' }))
    const dialog = await screen.findByRole('dialog')
    const field = within(dialog).getByLabelText(/e-mail correto/i)
    await user.clear(field)
    await user.type(field, 'gerente@bellavista.dev')
    await user.click(within(dialog).getByRole('button', { name: 'Corrigir e reenviar convite' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/e-mail já registrado/i)
  })

  it('trata e-mail repetido (409) e falha de envio (500) ao convidar mais um dono', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Convidar dono para Cantina Bella Vista' }))
    const dialog = await screen.findByRole('dialog')
    const field = within(dialog).getByLabelText(/e-mail do novo dono/i)
    await user.type(field, 'gerente@bellavista.dev')
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    expect(await within(dialog).findByText(/este e-mail já tem conta/i)).toBeInTheDocument()

    failInviteEmail((request) => request.method === 'POST' && request.url.endsWith('/owners'))
    await user.clear(field)
    await user.type(field, 'socia@bellavista.dev')
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    expect(await within(dialog).findByText(/gravado, mas o convite não foi enviado/i)).toBeInTheDocument()
  })

  it('copia o identificador do restaurante', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Copiar identificador de Cantina Bella Vista' }))
    await waitFor(async () => expect(await navigator.clipboard.readText()).toBe(IDS.restaurant))
  })

  it('recusa quem não é admin da plataforma', async () => {
    await render('owner')
    expect(await screen.findByText(/área restrita à administração da plataforma/i)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Novo restaurante' })).not.toBeInTheDocument()
  })
})

describe('RestaurantsPage (modo live — listagem ainda não existe)', () => {
  beforeEach(() => {
    envState.env.apiMode = 'live'
  })

  it('mantém as ações reais e guarda o que foi provisionado na sessão', async () => {
    await render()
    const user = userEvent.setup()
    expect(await screen.findByText(/listagem de restaurantes em desenvolvimento/i)).toBeInTheDocument()
    expect(screen.getByText(/nenhum restaurante provisionado nesta sessão/i)).toBeInTheDocument()
    expect(screen.queryByText(/prévia com dados de demonstração/i)).not.toBeInTheDocument()

    await provision(user, 'Pizzaria Nova', 'dona@pizzarianova.com')
    expect(await screen.findByText('Pizzaria Nova')).toBeInTheDocument()
    expect(screen.getByText(/convites enviados: dona@pizzarianova.com/i)).toBeInTheDocument()
    expect(window.sessionStorage.length).toBe(1)

    // Convida outro dono a partir da lista da sessão.
    await user.click(screen.getByRole('button', { name: 'Convidar dono para Pizzaria Nova' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText(/e-mail do novo dono/i), 'socio@pizzarianova.com')
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    expect(await screen.findByText(/convites enviados: dona@pizzarianova.com, socio@pizzarianova.com/i)).toBeInTheDocument()
  })

  it('convida dono pelo identificador e trata restaurante inexistente (404) e e-mail repetido (409)', async () => {
    await render()
    const user = userEvent.setup()
    const idField = await screen.findByLabelText(/identificador do restaurante/i)
    const emailField = screen.getByLabelText(/e-mail do novo dono/i)

    await user.type(idField, 'nao-existe')
    await user.type(emailField, 'socio@bellavista.dev')
    await user.click(screen.getByRole('button', { name: 'Enviar convite' }))
    expect(await screen.findByText(/restaurante não encontrado/i)).toBeInTheDocument()

    await user.clear(idField)
    await user.type(idField, IDS.restaurant)
    await user.clear(emailField)
    await user.type(emailField, 'dono@bellavista.dev')
    await user.click(screen.getByRole('button', { name: 'Enviar convite' }))
    expect(await screen.findByText(/este e-mail já tem conta/i)).toBeInTheDocument()

    await user.clear(emailField)
    await user.type(emailField, 'socio@bellavista.dev')
    await user.click(screen.getByRole('button', { name: 'Enviar convite' }))
    expect(await screen.findByText('Restaurante informado pelo identificador')).toBeInTheDocument()
    expect(screen.getByText(/convites enviados: socio@bellavista.dev/i)).toBeInTheDocument()
  })

  it('avisa quando o convite por identificador foi gravado mas o e-mail falhou', async () => {
    await render()
    const user = userEvent.setup()
    failInviteEmail((request) => request.method === 'POST' && request.url.endsWith('/owners'))
    await user.type(await screen.findByLabelText(/identificador do restaurante/i), IDS.restaurant)
    await user.type(screen.getByLabelText(/e-mail do novo dono/i), 'socio@bellavista.dev')
    await user.click(screen.getByRole('button', { name: 'Enviar convite' }))
    expect(await screen.findByText(/gravado, mas o convite não foi enviado/i)).toBeInTheDocument()
    expect(screen.getByText(/o e-mail já está registrado/i)).toBeInTheDocument()
  })
})

describe('withOwner', () => {
  it('cria a entrada, acumula donos sem duplicar e mantém o nome conhecido', () => {
    const first = withOwner([], { id: 'r1', name: 'Cantina' }, { id: 'u1', email: 'a@x.com' })
    const second = withOwner(first, { id: 'r1', name: null }, { id: 'u2', email: 'b@x.com' })
    const third = withOwner(second, { id: 'r1', name: null }, { id: 'u2', email: 'b@x.com' })
    expect(third).toEqual([
      { id: 'r1', name: 'Cantina', owners: [{ id: 'u1', email: 'a@x.com' }, { id: 'u2', email: 'b@x.com' }] },
    ])
  })
})
