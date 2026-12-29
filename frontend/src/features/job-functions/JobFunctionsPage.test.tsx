import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi, type MockInstance } from 'vitest'
import { toast } from '@/shared/ui/misc'
import { getServerDb, IDS, renderPage } from '@/test/render'
import { staffApi } from '@/entities/staff'
import { JobFunctionsPage } from './JobFunctionsPage'

// Modo de dados trocável por teste: `live` faz o cliente recusar as rotas PREVISTAS
// (`not_available`) sem tocar a rede — as rotas reais continuam indo ao mock instalado.
const envMock = vi.hoisted(() => ({
  apiBaseUrl: 'http://localhost:8000',
  apiMode: 'mock' as 'mock' | 'live',
  mockScenario: undefined as string | undefined,
}))
vi.mock('@/shared/config/env', () => ({ env: envMock }))

let toastSuccess: MockInstance

beforeEach(() => {
  toastSuccess = vi.spyOn(toast, 'success').mockImplementation(() => '')
})

afterEach(() => {
  envMock.apiMode = 'mock'
  toastSuccess.mockRestore()
})

const render = (options: Parameters<typeof renderPage>[1] = {}) =>
  renderPage(<JobFunctionsPage />, { route: '/funcoes', path: '/funcoes', ...options })

function rowOf(name: string): HTMLElement {
  const row = screen.getByRole('cell', { name }).closest('tr')
  if (!row) throw new Error(`linha de ${name} não encontrada`)
  return row
}

describe('JobFunctionsPage — catálogo', () => {
  it('lista o catálogo do restaurante com a habilitação por unidade (rota real, sem selo de prévia)', async () => {
    await render()
    expect(await screen.findByRole('cell', { name: 'Atendente' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'Funções' })).toBeInTheDocument()
    expect(screen.getAllByRole('row')).toHaveLength(7) // cabeçalho + 6 funções
    expect(await within(rowOf('Atendente')).findByText('Todas as unidades')).toBeInTheDocument()
    expect(within(rowOf('Pizzaiolo')).getByText('Centro')).toBeInTheDocument()
    expect(screen.queryByText(/prévia com dados de demonstração/i)).not.toBeInTheDocument()
  })

  it('mostra o convite a criar a primeira função quando o catálogo está vazio e cria por ali', async () => {
    await render({ scenario: 'empty' })
    expect(await screen.findByText('Nenhuma função ainda')).toBeInTheDocument()
    const user = userEvent.setup()
    await user.click(screen.getAllByRole('button', { name: 'Nova função' })[0] as HTMLElement)
    await user.type(await screen.findByLabelText(/nome da função/i), 'Cozinheiro')
    await user.click(screen.getByRole('button', { name: 'Criar função' }))
    expect(await screen.findByRole('cell', { name: 'Cozinheiro' })).toBeInTheDocument()
    expect(screen.queryByText('Nenhuma função ainda')).not.toBeInTheDocument()
  })

  it('cria uma função aparando os espaços e avisa o que aconteceu (dono: todas as unidades por padrão)', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Nova função' }))
    expect(within(screen.getByRole('dialog')).getByRole('radio', { name: 'Todas as unidades' })).toBeChecked()
    await user.type(await screen.findByLabelText(/nome da função/i), '  Sommelier ')
    await user.click(screen.getByRole('button', { name: 'Criar função' }))
    expect(await screen.findByRole('cell', { name: 'Sommelier' })).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(toastSuccess).toHaveBeenCalledWith('Função Sommelier criada.')
    expect(within(rowOf('Sommelier')).getByText('Todas as unidades')).toBeInTheDocument()
  })

  it('o dono pode criar a função já restrita a unidades específicas', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Nova função' }))
    const dialog = screen.getByRole('dialog')
    await user.type(within(dialog).getByLabelText(/nome da função/i), 'Sushiman')
    await user.click(within(dialog).getByRole('radio', { name: 'Só em unidades específicas' }))
    await user.click(within(dialog).getByRole('button', { name: 'Criar função' }))
    expect(await within(dialog).findByText('Escolha ao menos uma unidade.')).toBeInTheDocument()
    await user.click(within(dialog).getByRole('checkbox', { name: 'Shopping Norte' }))
    await user.click(within(dialog).getByRole('button', { name: 'Criar função' }))
    expect(await screen.findByRole('cell', { name: 'Sushiman' })).toBeInTheDocument()
    expect(within(rowOf('Sushiman')).getByText('Shopping Norte')).toBeInTheDocument()
  })

  it('valida o nome no cliente antes de chamar o servidor', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Nova função' }))
    await user.type(await screen.findByLabelText(/nome da função/i), '   ')
    await user.click(screen.getByRole('button', { name: 'Criar função' }))
    expect(await screen.findByText('O nome da função não pode ficar vazio.')).toBeInTheDocument()
    expect(toastSuccess).not.toHaveBeenCalled()
  })

  it('mostra o 409 de nome repetido dentro do diálogo, que continua aberto', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Nova função' }))
    await user.type(await screen.findByLabelText(/nome da função/i), 'Caixa')
    await user.click(screen.getByRole('button', { name: 'Criar função' }))
    const dialog = screen.getByRole('dialog')
    expect(await within(dialog).findByText(/já existe uma função com este nome/i)).toBeInTheDocument()
    expect(within(dialog).getByLabelText(/nome da função/i)).toHaveValue('Caixa')
  })

  it('renomeia uma função', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Renomear Bartender' }))
    const input = await screen.findByLabelText(/nome da função/i)
    expect(input).toHaveValue('Bartender')
    await user.clear(input)
    await user.type(input, 'Barman')
    await user.click(screen.getByRole('button', { name: 'Renomear função' }))
    expect(await screen.findByRole('cell', { name: 'Barman' })).toBeInTheDocument()
    expect(screen.queryByRole('cell', { name: 'Bartender' })).not.toBeInTheDocument()
    expect(toastSuccess).toHaveBeenCalledWith('Função renomeada para Barman.')
  })

  it('fecha sem chamar o servidor quando o nome não mudou', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Renomear Caixa' }))
    await screen.findByLabelText(/nome da função/i)
    await user.click(screen.getByRole('button', { name: 'Renomear função' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(toastSuccess).not.toHaveBeenCalled()
  })

  it('explica o 409 "em uso" dentro da confirmação ao apagar função atribuída', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Apagar Caixa' }))
    const dialog = await screen.findByRole('alertdialog')
    expect(within(dialog).getByText(/os desligados também contam/i)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Apagar Caixa' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/ainda está em uso por algum funcionário/i)
    expect(within(dialog).getByRole('alert')).toHaveTextContent(/troque a função desses funcionários/i)
    expect(toastSuccess).not.toHaveBeenCalled()
  })

  it('explica o 409 de função pedida numa escala: o motivo e a saída, sem id', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByRole('cell', { name: 'Caixa' })
    // Ninguém tem a função, e as escalas da semente continuam pedindo.
    for (const employee of getServerDb().employees) employee.job_function_ids = ['outra']
    await user.click(screen.getByRole('button', { name: 'Apagar Caixa' }))
    const dialog = await screen.findByRole('alertdialog')
    await user.click(within(dialog).getByRole('button', { name: 'Apagar Caixa' }))
    const alert = await within(dialog).findByRole('alert')
    expect(alert).toHaveTextContent(/pedida em alguma escala.*tire a unidade/i)
    expect(alert).not.toHaveTextContent(/d0000000/)
    expect(toastSuccess).not.toHaveBeenCalled()
  })

  it('apaga uma função que ninguém tem', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Nova função' }))
    await user.type(await screen.findByLabelText(/nome da função/i), 'Temporária')
    await user.click(screen.getByRole('button', { name: 'Criar função' }))
    await user.click(await screen.findByRole('button', { name: 'Apagar Temporária' }))
    const dialog = await screen.findByRole('alertdialog')
    await user.click(within(dialog).getByRole('button', { name: 'Apagar Temporária' }))
    await waitFor(() => expect(screen.queryByRole('cell', { name: 'Temporária' })).not.toBeInTheDocument())
    expect(toastSuccess).toHaveBeenCalledWith('Função Temporária apagada.')
  })

  it('mostra acesso negado ao funcionário e não oferece ações', async () => {
    await render({ as: 'employee' })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Nova função' })).not.toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })
})

describe('JobFunctionsPage — habilitação por unidade (prévia 3.11)', () => {
  it('o dono passa uma função para todas as unidades', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Editar unidades de Pizzaiolo' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByRole('checkbox', { name: 'Centro' })).toBeChecked()
    expect(within(dialog).getByRole('checkbox', { name: 'Shopping Norte' })).not.toBeChecked()
    await user.click(within(dialog).getByRole('radio', { name: 'Todas as unidades' }))
    await user.click(within(dialog).getByRole('button', { name: 'Salvar unidades' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(await within(rowOf('Pizzaiolo')).findByText('Todas as unidades')).toBeInTheDocument()
    expect(toastSuccess).toHaveBeenCalledWith('Pizzaiolo agora vale em todas as unidades.')
  })

  it('o dono restringe a unidades específicas', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Editar unidades de Pizzaiolo' }))
    const dialog = await screen.findByRole('dialog')
    await user.click(within(dialog).getByRole('checkbox', { name: 'Shopping Norte' }))
    await user.click(within(dialog).getByRole('button', { name: 'Salvar unidades' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(await within(rowOf('Pizzaiolo')).findByText('Shopping Norte')).toBeInTheDocument()
    expect(within(rowOf('Pizzaiolo')).getByText('Centro')).toBeInTheDocument()
    expect(toastSuccess).toHaveBeenCalledWith('Unidades de Pizzaiolo atualizadas.')
  })

  it('recusa restringir quando alguém de uma unidade removida ainda tem a função (409)', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Editar unidades de Bartender' }))
    const dialog = await screen.findByRole('dialog')
    await user.click(within(dialog).getByRole('radio', { name: 'Só em unidades específicas' }))
    await user.click(within(dialog).getByRole('button', { name: 'Salvar unidades' }))
    expect(await within(dialog).findByText('Escolha ao menos uma unidade.')).toBeInTheDocument()
    await user.click(within(dialog).getByRole('checkbox', { name: 'Shopping Norte' }))
    await user.click(within(dialog).getByRole('button', { name: 'Salvar unidades' }))
    expect(await within(dialog).findByText(/ainda tem esta função/i)).toBeInTheDocument()
    expect(toastSuccess).not.toHaveBeenCalled()
  })

  it('gerente não vê "todas as unidades" e só edita funções das suas unidades', async () => {
    await render({ as: 'manager' })
    const user = userEvent.setup()
    await screen.findByRole('cell', { name: 'Atendente' })
    await within(rowOf('Atendente')).findByText('Todas as unidades')
    expect(screen.queryByRole('button', { name: 'Editar unidades de Atendente' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Editar unidades de Pizzaiolo' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).queryByRole('radio')).not.toBeInTheDocument()
    expect(within(dialog).queryByRole('checkbox', { name: 'Shopping Norte' })).not.toBeInTheDocument()
    await user.click(within(dialog).getByRole('checkbox', { name: 'Centro' }))
    await user.click(within(dialog).getByRole('button', { name: 'Salvar unidades' }))
    expect(await within(dialog).findByText('Escolha ao menos uma unidade.')).toBeInTheDocument()
  })
})

describe('JobFunctionsPage — gerente e RH (regras da Stage 3.11 do backend)', () => {
  it('gerente cria função só nas próprias unidades, sem 403', async () => {
    await render({ as: 'manager' })
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Nova função' }))
    const dialog = screen.getByRole('dialog')
    // Sem "todas as unidades" (manage_tenant) e sem unidade fora do alcance dele.
    expect(within(dialog).queryByRole('radio')).not.toBeInTheDocument()
    expect(within(dialog).queryByRole('checkbox', { name: 'Shopping Norte' })).not.toBeInTheDocument()
    // A unidade em foco já vem marcada.
    expect(within(dialog).getByRole('checkbox', { name: 'Centro' })).toBeChecked()
    await user.type(within(dialog).getByLabelText(/nome da função/i), 'Sushiman')
    await user.click(within(dialog).getByRole('button', { name: 'Criar função' }))
    expect(await screen.findByRole('cell', { name: 'Sushiman' })).toBeInTheDocument()
    expect(within(rowOf('Sushiman')).getByText('Centro')).toBeInTheDocument()
    expect(toastSuccess).toHaveBeenCalledWith('Função Sushiman criada.')
  })

  it('gerente sem unidade marcada é avisado antes de chamar o servidor', async () => {
    await render({ as: 'manager' })
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Nova função' }))
    const dialog = screen.getByRole('dialog')
    await user.click(within(dialog).getByRole('checkbox', { name: 'Centro' }))
    expect(within(dialog).getByRole('checkbox', { name: 'Centro' })).not.toBeChecked()
    await user.type(within(dialog).getByLabelText(/nome da função/i), 'Sushiman')
    await user.click(within(dialog).getByRole('button', { name: 'Criar função' }))
    expect(await within(dialog).findByText('Escolha ao menos uma unidade.')).toBeInTheDocument()
    expect(toastSuccess).not.toHaveBeenCalled()
  })

  it('RH não renomeia nem apaga função de todas as unidades; gerencia as das suas unidades', async () => {
    await render({ as: 'hr' })
    await screen.findByRole('cell', { name: 'Atendente' })
    expect(screen.queryByRole('button', { name: 'Renomear Atendente' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Apagar Atendente' })).not.toBeInTheDocument()
    expect(within(rowOf('Atendente')).getByText('Só o dono altera')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Renomear Pizzaiolo' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Apagar Pizzaiolo' })).toBeInTheDocument()
  })
})

describe('JobFunctionsPage — alcance medido sobre as unidades do GET /me (modo live)', () => {
  // Antes da Stage 2.1, o modo live media o alcance sobre o diretório local do navegador (por
  // restaurante): um gerente do Centro com o Shopping no diretório via "Renomear/Apagar" numa
  // função só do Shopping e levava 403 (technical §3 da Stage 3.1). Agora a lista é a do servidor.
  const onlyShopping = { id: 'jf-shopping', tenant_id: IDS.restaurant, name: 'Sommelier', all_units: false, unit_ids: [IDS.shopping] }
  const onlyCentro = { id: 'jf-centro', tenant_id: IDS.restaurant, name: 'Confeiteiro', all_units: false, unit_ids: [IDS.centro] }

  afterEach(() => vi.restoreAllMocks())

  it.each(['manager', 'hr'] as const)('%s: ações só nas funções inteiramente dentro das unidades em que atua', async (account) => {
    envMock.apiMode = 'live'
    vi.spyOn(staffApi, 'listJobFunctions').mockResolvedValue([onlyCentro, onlyShopping])
    await render({ as: account })
    await screen.findByRole('cell', { name: 'Confeiteiro' })
    expect(screen.getByRole('button', { name: 'Renomear Confeiteiro' })).toBeInTheDocument()
    const shopping = rowOf('Sommelier')
    // O gerente (só Centro) não alcança a função do Shopping; o RH do piloto atua nas duas.
    const reaches = account === 'hr'
    expect(within(shopping).queryByRole('button', { name: 'Renomear Sommelier' }) !== null).toBe(reaches)
    expect(within(shopping).queryByRole('button', { name: 'Apagar Sommelier' }) !== null).toBe(reaches)
    expect(within(shopping).queryByRole('button', { name: 'Editar unidades de Sommelier' }) !== null).toBe(reaches)
  })
})
