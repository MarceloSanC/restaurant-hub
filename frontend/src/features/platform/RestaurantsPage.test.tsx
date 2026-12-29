import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getTransport, setTransport, type TransportRequest } from '@/shared/api/transport'
import { DESKTOP_QUERY } from '@/shared/lib/useMediaQuery'
import { getDb } from '@/test/helpers'
import { IDS, renderPage } from '@/test/render'
import { RestaurantsPage } from './RestaurantsPage'

// Modo LIVE no arquivo inteiro: rota ainda marcada como prevista falharia aqui com "em
// desenvolvimento" (o cliente não chamaria o transporte); o mock com o contrato real responde.
const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

/** Computador (tabela) ou celular (cartões); o default de cada teste é o computador. */
function setDesktop(desktop: boolean): void {
  vi.mocked(window.matchMedia).mockImplementation(
    (query: string) => ({ matches: desktop && query === DESKTOP_QUERY, media: query, addEventListener: vi.fn(), removeEventListener: vi.fn() }) as unknown as MediaQueryList,
  )
}
beforeEach(() => setDesktop(true))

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

describe('RestaurantsPage', () => {
  it('lista os restaurantes com donos, estado da conta e unidades', async () => {
    await render()
    expect(await screen.findByText('Cantina Bella Vista')).toBeInTheDocument()
    expect(screen.getByText('dono@bellavista.dev')).toBeInTheDocument()
    expect(screen.getByText('Sílvio Barros')).toBeInTheDocument()
    expect(screen.getByText('Ativo')).toBeInTheDocument()
    expect(screen.getByText('2 unidades')).toBeInTheDocument()
    expect(screen.queryByText(/prévia|em desenvolvimento/i)).not.toBeInTheDocument()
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
    expect(within(dialog).getByText(/corrigir e-mail/i)).toBeInTheDocument()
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

  it('no celular vira cartões, com o convite e a correção do e-mail fora de qualquer tabela que role', async () => {
    setDesktop(false)
    await render()
    const user = userEvent.setup()
    const card = (await screen.findByText('Cantina Bella Vista')).closest('li') as HTMLElement
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    expect(within(card).getByText('2 unidades')).toBeInTheDocument()
    await user.click(within(card).getByRole('button', { name: 'Convidar dono para Cantina Bella Vista' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText(/e-mail do novo dono/i), 'socia@bellavista.dev')
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    expect(await within(card).findByRole('button', { name: 'Corrigir e-mail de socia@bellavista.dev' })).toBeInTheDocument()
  })

  it('leva o nome do dono, aparado, ao provisionar e ao convidar; em branco, a conta fica sem nome', async () => {
    await render()
    const user = userEvent.setup()
    const nameOf = (email: string) => getDb().users.find((u) => u.email === email)?.name
    const invite = async (email: string, name?: string) => {
      await user.click(await screen.findByRole('button', { name: 'Convidar dono para Cantina Bella Vista' }))
      const dialog = await screen.findByRole('dialog')
      if (name) await user.type(within(dialog).getByLabelText('Nome (opcional)'), name)
      await user.type(within(dialog).getByLabelText(/e-mail do novo dono/i), email)
      await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    }
    await invite('socia@bellavista.dev', ' Sofia Lima ')
    await invite('socio@bellavista.dev')
    expect(nameOf('socia@bellavista.dev')).toBe('Sofia Lima')
    expect(nameOf('socio@bellavista.dev')).toBeNull()

    await user.click(screen.getByRole('button', { name: 'Novo restaurante' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText(/nome do restaurante/i), 'Pizzaria Nova')
    await user.type(within(dialog).getByLabelText('Nome do dono (opcional)'), 'Davi Rocha')
    await user.type(within(dialog).getByLabelText(/e-mail do dono/i), 'davi@pizzaria.dev')
    await user.click(within(dialog).getByRole('button', { name: 'Provisionar restaurante' }))
    expect(await screen.findByText('Pizzaria Nova')).toBeInTheDocument()
    expect(nameOf('davi@pizzaria.dev')).toBe('Davi Rocha')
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

  it('avisa que a correção foi gravada quando o convite não sai (500) e reenvia no mesmo diálogo', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByText('Cantina Bella Vista')
    await provision(user, 'Pizzaria Nova', 'dona@pizarianova.com')
    await user.click(await screen.findByRole('button', { name: 'Corrigir e-mail de dona@pizarianova.com' }))
    const dialog = await screen.findByRole('dialog')
    const field = within(dialog).getByLabelText(/e-mail correto/i)
    await user.clear(field)
    await user.type(field, 'dona@pizzarianova.com')
    const working = getTransport()
    failInviteEmail((request) => request.method === 'PATCH')
    await user.click(within(dialog).getByRole('button', { name: 'Corrigir e reenviar convite' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/o e-mail foi gravado, mas o convite .* não saiu/i)

    setTransport(working)
    await user.click(within(dialog).getByRole('button', { name: 'Corrigir e reenviar convite' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    await user.click(await screen.findByRole('button', { name: 'Corrigir e-mail de dona@pizzarianova.com' }))
    expect(within(await screen.findByRole('dialog')).getByLabelText(/e-mail correto/i)).toHaveValue('dona@pizzarianova.com')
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
