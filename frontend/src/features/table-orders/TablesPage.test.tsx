import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { ModuleSettings, TableOverview, TableService } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { toast } from '@/shared/ui/misc'
import { connectStoredSessionAuth, spyOnTransport } from '@/test/helpers'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { TablesPage } from './TablesPage'
import { WhereAmI } from './testkit'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const render = (as: TestAccount = 'manager', options: { unit?: string; scenario?: 'nominal' | 'empty'; before?: () => Promise<void> } = {}) =>
  renderPage(<TablesPage />, {
    route: `/u/${options.unit ?? IDS.centro}/mesas`,
    path: '/u/:unitId/mesas',
    as,
    scenario: options.scenario,
    before: options.before,
    extraRoutes: [{ path: '*', element: <WhereAmI /> }],
  })

const list = () => screen.findByRole('list', { name: 'Mesas' })
const titles = async () => within(await list()).getAllByRole('heading').map((h) => h.textContent)
const card = (name: string) => screen.getByRole('heading', { level: 2, name }).closest('li') as HTMLElement
const tables = () => apiFetch<TableOverview[]>(`/units/${IDS.centro}/tables`)
const tableNamed = async (name: string) => (await tables()).find((t) => t.name === name) as TableOverview
const menuOf = async (user: ReturnType<typeof userEvent.setup>, name: string, item: string) => {
  await list()
  await user.click(screen.getByRole('button', { name: `Mais ações: ${name}` }))
  await user.click(await screen.findByRole('menuitem', { name: item }))
}
const setOrdering = async (ordering: boolean) => {
  connectStoredSessionAuth()
  const { modules, version } = await apiFetch<ModuleSettings>('/module-settings')
  await apiFetch('/module-settings', { method: 'PUT', body: { modules: { ...modules, ordering }, expected_version: version } })
}

afterEach(() => {
  setTransport(fetchTransport)
  vi.restoreAllMocks()
})

describe('TablesPage — lista', () => {
  it('ordem natural (2 antes de 10), quem está ocupada e as desativadas à parte', async () => {
    await render()
    expect(await titles()).toEqual([
      ...['1', '2', '3', '4', '5', '6', '7', '8', '9', '10'].map((n) => `Mesa ${n}`),
      'Varanda 1',
      'Varanda 2',
    ])
    expect(within(card('Mesa 2')).getByText('Ocupada há 1h05')).toBeInTheDocument()
    expect(within(card('Mesa 1')).getByText('Livre')).toBeInTheDocument()
    expect(screen.getByText('3 de 12 mesas ocupadas')).toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'Mesas desativadas' })).getByText('Salão dos fundos')).toBeInTheDocument()
  })

  it('quem só atende não vê cadastro nem as desativadas', async () => {
    await render('employee')
    await list()
    expect(screen.queryByRole('button', { name: /Nova mesa|Mais ações/ })).toBeNull()
    expect(screen.queryByRole('link', { name: 'Imprimir QR codes' })).toBeNull()
    expect(screen.queryByText('Salão dos fundos')).toBeNull()
    expect(screen.getByRole('button', { name: 'Abrir mesa: Mesa 1' })).toBeEnabled()
  })

  it('unidade sem mesa: quem cadastra é convidado a criar', async () => {
    const user = userEvent.setup()
    await render('owner', { scenario: 'empty', before: () => setOrdering(true) })
    expect(await screen.findByText('Nenhuma mesa ainda')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Nova mesa' }))
    await user.type(await screen.findByLabelText(/Nome ou número/), '1')
    await user.click(screen.getByRole('button', { name: 'Criar mesa' }))
    expect(await titles()).toEqual(['Mesa 1'])
  })

  it('módulo desligado: a rota explica, e só o dono recebe o caminho para ligar', async () => {
    await render('owner', { before: () => setOrdering(false) })
    expect(await screen.findByText('O módulo Pedidos em mesa está desligado')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Abrir configurações de módulos' })).toHaveAttribute('href', '/configuracoes/modulos')
    expect(screen.queryByRole('list', { name: 'Mesas' })).toBeNull()
  })

  it('unidade fora do alcance recebe "Acesso negado", sem ficar insistindo', async () => {
    await render('employee', { unit: IDS.shopping })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})

describe('TablesPage — abrir', () => {
  it('abre a mesa livre e entra no atendimento', async () => {
    await render('employee')
    await list()
    await userEvent.click(screen.getByRole('button', { name: 'Abrir mesa: Mesa 1' }))
    const where = await screen.findByTestId('onde')
    const opened = (await tableNamed('1')).open_service
    expect(where).toHaveTextContent(`/u/${IDS.centro}/mesas/atendimento/${opened?.service_id}`)
    expect(opened).toMatchObject({ opened_by: IDS.users.employee })
  })

  it('outra pessoa abriu antes: leva ao atendimento que existe e explica, sem erro', async () => {
    const info = vi.spyOn(toast, 'info')
    const failed = vi.spyOn(toast, 'error')
    await render('employee')
    await list()
    const { table_id } = await tableNamed('1')
    const other = await apiFetch<TableService>(`/units/${IDS.centro}/tables/${table_id}/services`, { method: 'POST' })
    await userEvent.click(screen.getByRole('button', { name: 'Abrir mesa: Mesa 1' }))
    expect(await screen.findByTestId('onde')).toHaveTextContent(`/mesas/atendimento/${other.service_id}`)
    expect(info).toHaveBeenCalledWith('Mesa 1 já estava aberta por outra pessoa da equipe. Este é o atendimento dela.')
    expect(failed).not.toHaveBeenCalled()
  })
})

describe('TablesPage — cadastro', () => {
  it('nome repetido é recusado dentro do diálogo; renomear funciona', async () => {
    const user = userEvent.setup()
    await render()
    await menuOf(user, 'Mesa 1', 'Renomear')
    const field = await screen.findByLabelText(/Nome ou número/)
    await user.clear(field)
    await user.type(field, '2')
    await user.click(screen.getByRole('button', { name: 'Salvar nome' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Já existe uma mesa com este nome na unidade')
    await user.clear(field)
    await user.type(field, 'Janela')
    await user.click(screen.getByRole('button', { name: 'Salvar nome' }))
    expect(await screen.findByRole('heading', { name: 'Janela' })).toBeInTheDocument()
  })

  it('desativar mesa ocupada explica o que fazer; a livre sai da lista e volta ao reativar', async () => {
    const user = userEvent.setup()
    await render()
    await menuOf(user, 'Mesa 2', 'Desativar')
    await user.click(await screen.findByRole('button', { name: 'Desativar mesa' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Encerre o atendimento antes de desativá-la')
    await user.click(screen.getByRole('button', { name: 'Cancelar' }))

    await menuOf(user, 'Mesa 1', 'Desativar')
    await user.click(await screen.findByRole('button', { name: 'Desativar mesa' }))
    await user.click(await screen.findByRole('button', { name: 'Reativar Mesa 1' }))
    expect(await screen.findByRole('button', { name: 'Abrir mesa: Mesa 1' })).toBeInTheDocument()
  })

  it('trocar o QR code avisa que o impresso para de valer e leva à impressão do novo', async () => {
    const user = userEvent.setup()
    await render()
    const before = await tableNamed('1')
    await menuOf(user, 'Mesa 1', 'Trocar QR code')
    const dialog = await screen.findByRole('alertdialog', { name: 'Trocar o QR code: Mesa 1?' })
    expect(dialog).toHaveTextContent('O QR code impresso que está na mesa para de funcionar na hora')
    expect((await tableNamed('1')).code).toBe(before.code)
    await user.click(within(dialog).getByRole('button', { name: 'Trocar QR code' }))
    expect(await screen.findByTestId('onde')).toHaveTextContent(`/mesas/qr-codes?mesa=${before.table_id}`)
    expect((await tableNamed('1')).code).not.toBe(before.code)
  })
})

describe('TablesPage — sem conexão', () => {
  it('a primeira leitura falha: mostra o erro e a nova tentativa', async () => {
    let down = true
    await render('employee', {
      before: async () => {
        spyOnTransport().intercept((r) => {
          if (down && r.url.endsWith('/tables')) throw new Error('sem rede')
          return undefined
        })
      },
    })
    expect(await screen.findByText('Não foi possível carregar')).toBeInTheDocument()
    down = false
    await userEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }))
    await waitFor(async () => expect(await titles()).toHaveLength(12))
  })
})
