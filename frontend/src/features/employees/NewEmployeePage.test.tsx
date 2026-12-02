import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useParams } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi, type MockInstance } from 'vitest'
import { getTransport, setTransport } from '@/shared/api/transport'
import { toast } from '@/shared/ui/misc'
import { staffApi } from '@/entities/staff'
import { IDS, renderPage } from '@/test/render'
import { NewEmployeePage } from './NewEmployeePage'

// `live` = backend real sem as rotas previstas (o cliente as recusa com `not_available`).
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

const PATH = '/u/:unitId/equipe/novo'

function Detail() {
  const { employeeId } = useParams()
  return <p>Ficha aberta: {employeeId}</p>
}

const render = (options: Parameters<typeof renderPage>[1] = {}) =>
  renderPage(<NewEmployeePage />, {
    route: `/u/${IDS.centro}/equipe/novo`,
    path: PATH,
    as: 'manager',
    extraRoutes: [
      { path: '/u/:unitId/equipe/:employeeId', element: <Detail /> },
      { path: '/u/:unitId/equipe', element: <p>Lista da equipe</p> },
    ],
    ...options,
  })

async function created(unitId: string, name: string) {
  const list = await staffApi.listEmployees(unitId, true)
  const employee = list.find((item) => item.name === name)
  if (!employee) throw new Error(`${name} não foi cadastrado`)
  return employee
}

describe('NewEmployeePage', () => {
  it('cadastra com jornada fixa (aceita vírgula), funções e preferência, e abre a ficha', async () => {
    await render()
    const user = userEvent.setup()
    await user.type(await screen.findByLabelText(/^nome/i), '  Lia Campos ')
    await user.type(screen.getByLabelText(/horas por semana/i), '22,5')
    await user.click(screen.getByRole('checkbox', { name: 'Cozinheiro' }))
    await user.click(screen.getByRole('checkbox', { name: 'Atendente' }))
    await user.click(screen.getByRole('checkbox', { name: 'Noite' }))
    await user.click(screen.getByRole('checkbox', { name: 'Manhã' }))
    await user.click(screen.getByRole('button', { name: 'Cadastrar funcionário' }))

    expect(await screen.findByText(/^Ficha aberta: /)).toBeInTheDocument()
    const employee = await created(IDS.centro, 'Lia Campos')
    expect(screen.getByText(`Ficha aberta: ${employee.id}`)).toBeInTheDocument()
    expect(employee.workload_profile).toEqual({ type: 'fixed', weekly_hours: '22.5' })
    expect(employee.shift_preference).toEqual(['morning', 'night'])
    expect(employee.job_function_ids).toHaveLength(2)
    expect(employee).toMatchObject({ active: true, user_id: null, unit_id: IDS.centro })
    expect(toastSuccess).toHaveBeenCalledWith('Cadastro de Lia Campos criado.')
  })

  it('cadastra sob demanda e sem preferência (null, nunca lista vazia)', async () => {
    await render()
    const user = userEvent.setup()
    await user.type(await screen.findByLabelText(/^nome/i), 'Extra Fim de Semana')
    await user.click(screen.getByRole('radio', { name: 'Sob demanda' }))
    expect(screen.queryByLabelText(/horas por semana/i)).not.toBeInTheDocument()
    await user.click(screen.getByRole('checkbox', { name: 'Bartender' }))
    await user.click(screen.getByRole('button', { name: 'Cadastrar funcionário' }))

    expect(await screen.findByText(/^Ficha aberta: /)).toBeInTheDocument()
    const employee = await created(IDS.centro, 'Extra Fim de Semana')
    expect(employee.workload_profile).toEqual({ type: 'on_demand' })
    expect(employee.shift_preference).toBeNull()
  })

  it('valida nome, carga e funções no cliente antes de enviar', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Cadastrar funcionário' }))
    expect(await screen.findByText('O nome não pode ficar vazio.')).toBeInTheDocument()
    expect(screen.getByText('Informe as horas por semana (ex.: 44 ou 22,5).')).toBeInTheDocument()
    expect(screen.getByText('Escolha ao menos uma função.')).toBeInTheDocument()

    await user.type(screen.getByLabelText(/horas por semana/i), '0')
    await user.click(screen.getByRole('button', { name: 'Cadastrar funcionário' }))
    expect(await screen.findByText('A carga semanal precisa ser maior que zero.')).toBeInTheDocument()
    expect(screen.queryByText(/^Ficha aberta/)).not.toBeInTheDocument()
    expect(toastSuccess).not.toHaveBeenCalled()
  })

  it('mostra o erro do servidor dentro do formulário', async () => {
    await render()
    const inner = getTransport()
    setTransport((request) =>
      request.method === 'POST' && request.url.endsWith('/employees')
        ? Promise.resolve({
            status: 404,
            body: { detail: "função de trabalho não encontrada: 'd0000000-0000-4000-8000-000000000005'", type: 'staff_error' },
          })
        : inner(request),
    )
    const user = userEvent.setup()
    await user.type(await screen.findByLabelText(/^nome/i), 'Lia Campos')
    await user.type(screen.getByLabelText(/horas por semana/i), '44')
    await user.click(screen.getByRole('checkbox', { name: 'Cozinheiro' }))
    await user.click(screen.getByRole('button', { name: 'Cadastrar funcionário' }))
    expect(await screen.findByText(/uma das funções escolhidas não existe mais no catálogo/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/^nome/i)).toHaveValue('Lia Campos')
  })

  it('"Cancelar" volta para a lista da equipe', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('link', { name: 'Cancelar' }))
    expect(await screen.findByText('Lista da equipe')).toBeInTheDocument()
  })

  it('com o catálogo vazio, manda criar uma função antes', async () => {
    await render({ scenario: 'empty' })
    expect(await screen.findByText('Crie uma função antes de cadastrar')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Abrir funções' })).toHaveAttribute('href', '/funcoes')
    expect(screen.queryByRole('button', { name: 'Cadastrar funcionário' })).not.toBeInTheDocument()
  })

  it('mostra acesso negado ao funcionário', async () => {
    await render({ as: 'employee' })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cadastrar funcionário' })).not.toBeInTheDocument()
  })

  it('prévia 3.11: oferece só as funções habilitadas na unidade', async () => {
    await render({ as: 'owner', route: `/u/${IDS.shopping}/equipe/novo` })
    expect(await screen.findByRole('checkbox', { name: 'Cozinheiro' })).toBeInTheDocument()
    expect(screen.queryByRole('checkbox', { name: 'Pizzaiolo' })).not.toBeInTheDocument() // só no Centro
  })

  it('modo live (sem a Stage 3.11): oferece o catálogo inteiro do restaurante', async () => {
    envMock.apiMode = 'live'
    await render({ as: 'owner', route: `/u/${IDS.shopping}/equipe/novo` })
    expect(await screen.findByRole('checkbox', { name: 'Cozinheiro' })).toBeInTheDocument()
    expect(screen.getByRole('checkbox', { name: 'Pizzaiolo' })).toBeInTheDocument()
  })
})
