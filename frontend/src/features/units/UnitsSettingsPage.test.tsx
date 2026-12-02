import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getTransport, setTransport } from '@/shared/api/transport'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { timezoneLabel, timezoneOptions } from './timezones'
import { UnitsSettingsPage } from './UnitsSettingsPage'

// `env` mutável: cada teste escolhe o modo (o mock real continua servindo as rotas REAIS).
const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'mock' as 'mock' | 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

beforeEach(() => {
  envState.env.apiMode = 'mock'
})

const DIRECTORY_KEY = `rh:unit-directory:${IDS.restaurant}`

const render = (as: TestAccount = 'owner') =>
  renderPage(<UnitsSettingsPage />, { route: '/configuracoes/unidades', path: '/configuracoes/unidades', as })

async function createUnit(user: ReturnType<typeof userEvent.setup>, name: string) {
  await user.click(await screen.findByRole('button', { name: 'Nova unidade' }))
  const dialog = await screen.findByRole('dialog')
  await user.type(within(dialog).getByLabelText(/nome da unidade/i), name)
  await user.click(within(dialog).getByRole('button', { name: 'Criar unidade' }))
}

describe('UnitsSettingsPage (modo demonstração)', () => {
  it('mostra o restaurante e as unidades com o fuso', async () => {
    await render()
    expect(await screen.findByText('Cantina Bella Vista')).toBeInTheDocument()
    expect(screen.getByText(IDS.restaurant)).toBeInTheDocument()
    const row = screen.getByText('Shopping Norte').closest('tr') as HTMLElement
    expect(within(row).getByText(/horário de brasília/i)).toBeInTheDocument()
    expect(screen.getByText('Centro')).toBeInTheDocument()
    expect(screen.getByText(/horários de parede da unidade/i)).toBeInTheDocument()
    expect(screen.queryByText(/a api ainda não lista as unidades/i)).not.toBeInTheDocument()
  })

  it('cria uma unidade e ela aparece na lista', async () => {
    await render()
    const user = userEvent.setup()
    await createUnit(user, 'Praia')
    expect(await screen.findByText('Praia')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    // Com `GET /me` disponível, nada vai para o diretório local.
    expect(window.localStorage.getItem(DIRECTORY_KEY)).toBeNull()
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

  it('renomeia a unidade e troca o fuso (rota prevista)', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Editar Centro' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Prévia')).toBeInTheDocument()
    const name = within(dialog).getByLabelText(/nome da unidade/i)
    await user.clear(name)
    await user.type(name, 'Centro Histórico')
    await user.selectOptions(within(dialog).getByLabelText(/fuso horário/i), 'America/Manaus')
    await user.click(within(dialog).getByRole('button', { name: 'Salvar unidade' }))
    const row = (await screen.findByText('Centro Histórico')).closest('tr') as HTMLElement
    expect(within(row).getByText(/manaus/i)).toBeInTheDocument()
  })

  it.each(['manager', 'hr', 'employee'] as const)('nega o acesso ao papel %s', async (account) => {
    await render(account)
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Nova unidade' })).not.toBeInTheDocument()
  })
})

describe('UnitsSettingsPage (modo live — sem listagem de unidades)', () => {
  beforeEach(() => {
    envState.env.apiMode = 'live'
  })

  it('explica o diretório local e mantém a criação real, que alimenta o diretório', async () => {
    await render()
    const user = userEvent.setup()
    expect(await screen.findByText(/a api ainda não lista as unidades/i)).toBeInTheDocument()
    expect(screen.getByText('Nenhuma unidade ainda')).toBeInTheDocument()
    expect(screen.getByText(/renomear unidade e ajustar o fuso: ainda não disponível/i)).toBeInTheDocument()
    expect(screen.getByText(/a api ainda não devolve os dados do restaurante/i)).toBeInTheDocument()

    await createUnit(user, 'Praia')
    expect(await screen.findByText('Praia')).toBeInTheDocument()
    const stored = JSON.parse(window.localStorage.getItem(DIRECTORY_KEY) ?? '[]') as Array<{ name: string; timezone: string }>
    expect(stored).toEqual([expect.objectContaining({ name: 'Praia', timezone: 'America/Sao_Paulo', restaurant_id: IDS.restaurant })])
    // Edição é rota prevista: não é oferecida no modo live.
    expect(screen.queryByRole('button', { name: 'Editar Praia' })).not.toBeInTheDocument()
  })

  it('adiciona uma unidade existente pelo identificador e a remove da lista', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Adicionar unidade existente' }))
    const dialog = await screen.findByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Adicionar à lista' }))
    expect(await within(dialog).findByText('Informe o identificador da unidade.')).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText(/identificador da unidade/i), IDS.centro)
    await user.type(within(dialog).getByLabelText(/nome da unidade/i), 'Centro')
    await user.click(within(dialog).getByRole('button', { name: 'Adicionar à lista' }))
    expect(await screen.findByText('Centro')).toBeInTheDocument()
    expect(screen.getByText(IDS.centro)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Remover Centro da lista' }))
    const confirm = await screen.findByRole('alertdialog')
    expect(within(confirm).getByText(/continua existindo no servidor/i)).toBeInTheDocument()
    await user.click(within(confirm).getByRole('button', { name: 'Remover da lista' }))
    await waitFor(() => expect(screen.queryByText('Centro')).not.toBeInTheDocument())
    expect(window.localStorage.getItem(DIRECTORY_KEY)).toBe('[]')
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
