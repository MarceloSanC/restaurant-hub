import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getTransport, setTransport } from '@/shared/api/transport'
import { DESKTOP_QUERY } from '@/shared/lib/useMediaQuery'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { timezoneLabel, timezoneOptions } from './timezones'
import { UnitsSettingsPage } from './UnitsSettingsPage'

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

const render = (as: TestAccount = 'owner') =>
  renderPage(<UnitsSettingsPage />, { route: '/configuracoes/unidades', path: '/configuracoes/unidades', as })

async function createUnit(user: ReturnType<typeof userEvent.setup>, name: string) {
  await user.click(await screen.findByRole('button', { name: 'Nova unidade' }))
  const dialog = await screen.findByRole('dialog')
  await user.type(within(dialog).getByLabelText(/nome da unidade/i), name)
  await user.click(within(dialog).getByRole('button', { name: 'Criar unidade' }))
}

describe('UnitsSettingsPage', () => {
  it('mostra o restaurante e as unidades com o fuso', async () => {
    await render()
    expect(await screen.findByText('Cantina Bella Vista')).toBeInTheDocument()
    expect(screen.getByText(IDS.restaurant)).toBeInTheDocument()
    const row = screen.getByText('Shopping Norte').closest('tr') as HTMLElement
    expect(within(row).getByText(/horário de brasília/i)).toBeInTheDocument()
    expect(screen.getByText('Centro')).toBeInTheDocument()
    expect(screen.getByText(/horários de parede da unidade/i)).toBeInTheDocument()
    expect(screen.queryByText(/prévia|ainda não disponível|em desenvolvimento/i)).not.toBeInTheDocument()
  })

  it('cria uma unidade e ela aparece na lista', async () => {
    await render()
    const user = userEvent.setup()
    await createUnit(user, 'Praia')
    expect(await screen.findByText('Praia')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    // A lista é a do `GET /me`, refeita depois da criação — em ordem de nome.
    const names = screen.getAllByRole('row').slice(1).map((row) => within(row).getAllByRole('cell')[0]?.querySelector('span')?.textContent)
    expect(names).toEqual(['Centro', 'Praia', 'Shopping Norte'])
    expect(Object.keys(window.localStorage).filter((key) => key.includes('unit-directory'))).toEqual([])
  })

  it('cria a unidade com o fuso escolhido (padrão: horário de Brasília)', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Nova unidade' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByLabelText(/fuso horário/i)).toHaveValue('America/Sao_Paulo')
    await user.type(within(dialog).getByLabelText(/nome da unidade/i), 'Manaus Centro')
    await user.selectOptions(within(dialog).getByLabelText(/fuso horário/i), 'America/Manaus')
    await user.click(within(dialog).getByRole('button', { name: 'Criar unidade' }))
    const row = (await screen.findByText('Manaus Centro')).closest('tr') as HTMLElement
    expect(within(row).getByText(/UTC−4/)).toBeInTheDocument()
  })

  it('valida o nome no cliente antes de enviar', async () => {
    await render()
    const user = userEvent.setup()
    await createUnit(user, '   ')
    expect(await screen.findByText('Informe o nome da unidade.')).toBeInTheDocument()
  })

  it('mostra o erro do servidor dentro do diálogo (403)', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByText('Centro')
    const real = getTransport()
    setTransport(async (request) =>
      request.method === 'POST' && request.url.endsWith('/units')
        ? { status: 403, body: { detail: 'acesso negado', type: 'forbidden' } }
        : real(request),
    )
    await createUnit(user, 'Praia')
    expect(await within(screen.getByRole('dialog')).findByRole('alert')).toHaveTextContent(/não tem permissão/i)
  })

  it('troca só o fuso da unidade', async () => {
    await render()
    const user = userEvent.setup()
    const requests: Array<{ url: string; body: unknown }> = []
    const real = getTransport()
    setTransport(async (request) => {
      if (request.method === 'PATCH') requests.push({ url: request.url, body: request.body })
      return real(request)
    })
    await user.click(await screen.findByRole('button', { name: 'Trocar fuso de Centro' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).queryByRole('textbox')).not.toBeInTheDocument()
    expect(within(dialog).getByLabelText(/fuso horário/i)).toHaveValue('America/Sao_Paulo')
    await user.selectOptions(within(dialog).getByLabelText(/fuso horário/i), 'America/Manaus')
    await user.click(within(dialog).getByRole('button', { name: 'Salvar fuso' }))
    await waitFor(() => expect(within(screen.getByText('Centro').closest('tr') as HTMLElement).getByText(/manaus/i)).toBeInTheDocument())
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(requests).toEqual([{ url: `/api/v1/restaurants/${IDS.restaurant}/units/${IDS.centro}`, body: { timezone: 'America/Manaus' } }])
  })

  it('renomeia a unidade mandando só o nome', async () => {
    await render()
    const user = userEvent.setup()
    const requests: unknown[] = []
    const real = getTransport()
    setTransport(async (request) => {
      if (request.method === 'PATCH') requests.push(request.body)
      return real(request)
    })
    await user.click(await screen.findByRole('button', { name: 'Renomear Centro' }))
    const dialog = await screen.findByRole('dialog')
    const field = within(dialog).getByLabelText(/nome da unidade/i)
    expect(field).toHaveValue('Centro')
    await user.clear(field)
    await user.click(within(dialog).getByRole('button', { name: 'Salvar nome' }))
    expect(await within(dialog).findByText('Informe o nome da unidade.')).toBeInTheDocument()
    expect(requests).toEqual([])

    await user.type(field, 'Matriz')
    await user.click(within(dialog).getByRole('button', { name: 'Salvar nome' }))
    expect(await screen.findByRole('button', { name: 'Renomear Matriz' })).toBeInTheDocument()
    expect(screen.queryByText('Centro')).not.toBeInTheDocument()
    expect(requests).toEqual([{ name: 'Matriz' }])
  })

  it('mostra a recusa do nome dentro do diálogo e descarta o que foi digitado ao fechar', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Renomear Centro' }))
    const real = getTransport()
    setTransport(async (request) =>
      request.method === 'PATCH' ? { status: 403, body: { detail: 'acesso negado', type: 'forbidden' } } : real(request),
    )
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText(/nome da unidade/i), ' 2')
    await user.click(within(dialog).getByRole('button', { name: 'Salvar nome' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/não tem permissão/i)
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }))
    await user.click(await screen.findByRole('button', { name: 'Renomear Centro' }))
    expect(within(await screen.findByRole('dialog')).getByLabelText(/nome da unidade/i)).toHaveValue('Centro')
  })

  it('mostra a recusa do fuso dentro do diálogo (422) e descarta a escolha ao fechar', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Trocar fuso de Centro' }))
    const real = getTransport()
    setTransport(async (request) =>
      request.method === 'PATCH' ? { status: 422, body: { detail: 'fuso horário inválido', type: 'identity_error' } } : real(request),
    )
    const dialog = await screen.findByRole('dialog')
    await user.selectOptions(within(dialog).getByLabelText(/fuso horário/i), 'America/Manaus')
    await user.click(within(dialog).getByRole('button', { name: 'Salvar fuso' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/fuso horário inválido/i)
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }))
    await user.click(await screen.findByRole('button', { name: 'Trocar fuso de Centro' }))
    expect(within(await screen.findByRole('dialog')).getByLabelText(/fuso horário/i)).toHaveValue('America/Sao_Paulo')
  })

  it('no celular vira lista de cartões, com o fuso e as mesmas ações', async () => {
    setDesktop(false)
    await render()
    const card = (await screen.findByText('Shopping Norte')).closest('li') as HTMLElement
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    expect(within(card).getByText(/horário de brasília/i)).toBeInTheDocument()
    expect(within(card).getByRole('button', { name: 'Trocar fuso de Shopping Norte' })).toBeInTheDocument()
    expect(within(card).getByRole('button', { name: 'Renomear Shopping Norte' })).toBeInTheDocument()
  })

  it.each(['manager', 'hr', 'employee'] as const)('nega o acesso ao papel %s', async (account) => {
    await render(account)
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Nova unidade' })).not.toBeInTheDocument()
  })
})

describe('timezones', () => {
  it('rotula fusos conhecidos e mantém um fuso fora da lista como opção', () => {
    expect(timezoneLabel('America/Sao_Paulo')).toMatch(/brasília/i)
    expect(timezoneLabel('Europe/Lisbon')).toBe('Europe/Lisbon')
    expect(timezoneOptions('Europe/Lisbon')[0]).toEqual({ id: 'Europe/Lisbon', label: 'Europe/Lisbon' })
    expect(timezoneOptions('America/Manaus').some((tz) => tz.id === 'Europe/Lisbon')).toBe(false)
  })
})
