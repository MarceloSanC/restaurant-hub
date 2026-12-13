import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/shared/api/errors'
import { PLANNED } from '@/shared/api/planned'
import type { MySchedule, MyShift } from '@/shared/api/schema'
import { env } from '@/shared/config/env'
import { hubApi } from '@/entities/hub'
import { MODULES, setModuleEnabled } from '@/entities/modules'
import { scheduleApi } from '@/entities/schedule'
import { staffApi } from '@/entities/staff'
import { workspaceApi } from '@/entities/workspace'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { HomePage } from './HomePage'
import { nextShift } from './next-shift'
import { quickActions } from './quick-actions'

/** Quinta-feira, 19/11/2026, 14:00 — semana de 16 a 22/11. */
const NOW = new Date(2026, 10, 19, 14, 0, 0)
const mutableEnv = env as { apiMode: 'live' | 'mock' }

const renderHome = (as: TestAccount, scenario?: 'nominal' | 'empty') => renderPage(<HomePage />, { route: '/', path: '/', as, scenario })

function stat(label: string): HTMLElement {
  const card = screen.getByText(label).parentElement?.parentElement
  if (!card) throw new Error(`indicador ausente: ${label}`)
  return card
}

const actionLinks = () => {
  const card = screen.getByRole('heading', { level: 2, name: 'Ações rápidas' }).closest('section')
  if (!card) throw new Error('cartão de ações ausente')
  return within(card)
    .getAllByRole('link')
    .map((link) => [link.textContent, link.getAttribute('href')])
}

function shift(day: string, start: string, end: string, overrides: Partial<MyShift> = {}): MyShift {
  return {
    schedule_id: 's1',
    band_id: `b-${start}`,
    assignment_id: `a-${start}`,
    employee_id: 'e0000000-0000-4000-8000-000000000001',
    operational_day: day,
    start,
    end,
    job_function_id: 'f1',
    job_function_name: 'Atendente',
    worked_minutes: 300,
    ...overrides,
  }
}

const mySchedule = (shifts: MyShift[]): MySchedule => ({ first_day: '2026-11-18', last_day: '2026-12-03', shifts })

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: NOW })
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  mutableEnv.apiMode = 'mock'
  setModuleEnabled(IDS.restaurant, 'delivery', true)
})

describe('HomePage — gestão', () => {
  it('dono: unidade em foco em números reais, a semana da escala e todos os atalhos', async () => {
    await renderHome('owner')
    expect(await screen.findByText('Funcionários ativos')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'Início' })).toBeInTheDocument()
    expect(screen.getByText('Dono')).toBeInTheDocument()
    expect(screen.getByText('Cantina Bella Vista')).toBeInTheDocument()
    expect(screen.getByText('Centro')).toBeInTheDocument()

    expect(await within(stat('Funcionários ativos')).findByText('10')).toBeInTheDocument()
    expect(within(stat('Sem login')).getByText('9')).toBeInTheDocument()
    expect(await within(stat('Funções')).findByText('6')).toBeInTheDocument()
    expect(await within(stat('Cobertura da semana')).findByText('78%')).toBeInTheDocument()
    expect(within(stat('Cobertura da semana')).getByText('58 de 74 vagas preenchidas')).toBeInTheDocument()
    expect(within(stat('Horas escaladas na semana')).getByText('287h')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Abrir o hub de análise' })).toHaveAttribute('href', '/hub')

    expect(actionLinks()).toEqual([
      ['Novo funcionário', `/u/${IDS.centro}/equipe/novo`],
      ['Montar escala', `/u/${IDS.centro}/escalas`],
      ['Ver calendário', `/u/${IDS.centro}/calendario`],
      ['Convidar usuário', '/configuracoes/usuarios'],
      ['Configurar validações', '/configuracoes/escala'],
    ])
    // Restaurante em operação não mostra o roteiro de primeiros passos.
    expect(screen.queryByText('Primeiros passos')).not.toBeInTheDocument()

    const modules = screen.getByRole('heading', { level: 2, name: 'Módulos' }).closest('section')
    if (!modules) throw new Error('faixa de módulos ausente')
    expect(within(modules).getAllByRole('listitem')).toHaveLength(MODULES.length)
    expect(within(modules).getByRole('link', { name: /Hub de análise/ })).toHaveAttribute('href', '/modulos/hub')
    expect(within(modules).getByRole('link', { name: 'Ver todos os módulos' })).toHaveAttribute('href', '/modulos')
  })

  it('gerente: mesmos números, sem o atalho que é só do dono', async () => {
    await renderHome('manager')
    await screen.findByText('Funcionários ativos')
    expect(await within(stat('Funcionários ativos')).findByText('10')).toBeInTheDocument()
    expect(screen.getByText('Gerente')).toBeInTheDocument()
    expect(await within(stat('Cobertura da semana')).findByText('78%')).toBeInTheDocument()
    expect(actionLinks().map(([label]) => label)).toEqual(['Novo funcionário', 'Montar escala', 'Ver calendário', 'Convidar usuário'])
  })

  it('RH: equipe e funções, sem os indicadores do hub nem montar escala', async () => {
    const overview = vi.spyOn(hubApi, 'overview')
    await renderHome('hr')
    await screen.findByText('Funcionários ativos')
    expect(await within(stat('Funcionários ativos')).findByText('10')).toBeInTheDocument()
    expect(screen.getByText('RH')).toBeInTheDocument()
    expect(await within(stat('Funções')).findByText('6')).toBeInTheDocument()
    expect(screen.queryByText('Cobertura da semana')).not.toBeInTheDocument()
    expect(screen.queryByText('Horas escaladas na semana')).not.toBeInTheDocument()
    expect(actionLinks().map(([label]) => label)).toEqual(['Novo funcionário', 'Ver calendário', 'Convidar usuário'])
    expect(overview).not.toHaveBeenCalled()
  })

  it('restaurante vazio: primeiros passos na ordem unidade → funções → equipe → escala', async () => {
    await renderHome('owner', 'empty')
    expect(await screen.findByText('Primeiros passos')).toBeInTheDocument()
    // O passo da escala depende do hub: espera a semana carregar antes de ler a lista.
    expect(await within(stat('Cobertura da semana')).findByText('Sem escala nesta semana')).toBeInTheDocument()
    expect(screen.getByText(/1 de 4 concluídos/)).toBeInTheDocument()
    const steps = screen.getAllByRole('listitem').filter((item) => item.closest('ol'))
    expect(steps.map((item) => item.querySelector('p')?.textContent?.replace(/\s+/g, ' ').trim())).toEqual([
      '1. Criar a unidade — feito',
      '2. Criar as funções — pendente',
      '3. Cadastrar a equipe — pendente',
      '4. Montar a escala — pendente',
    ])
    expect(screen.getByText('Matriz já existe.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Criar funções' })).toHaveAttribute('href', '/funcoes')
    expect(screen.getByRole('link', { name: 'Cadastrar funcionário' })).toHaveAttribute('href', `/u/${IDS.centro}/equipe/novo`)
    expect(screen.getAllByRole('link', { name: 'Montar escala' })).toHaveLength(2)

    expect(within(stat('Funcionários ativos')).getByText('0')).toBeInTheDocument()
    expect(within(stat('Funções')).getByText('0')).toBeInTheDocument()
  })

  it('restaurante vazio para o RH: a escala fica "a conferir" e sem botão', async () => {
    await renderHome('hr', 'empty')
    expect(await screen.findByText('Primeiros passos')).toBeInTheDocument()
    expect(screen.getByText(/O gerente ou o dono montam e publicam a escala/)).toBeInTheDocument()
    expect(screen.getByText(/a conferir/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Montar escala' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Criar funções' })).toBeInTheDocument()
  })

  it('a faixa de módulos respeita o que o dono ocultou', async () => {
    setModuleEnabled(IDS.restaurant, 'delivery', false)
    await renderHome('owner')
    const modules = (await screen.findByRole('heading', { level: 2, name: 'Módulos' })).closest('section')
    if (!modules) throw new Error('faixa de módulos ausente')
    expect(within(modules).getAllByRole('listitem')).toHaveLength(MODULES.length - 1)
    expect(within(modules).queryByRole('link', { name: /Delivery/ })).not.toBeInTheDocument()
  })

  it('uma consulta que falha só afeta o próprio indicador', async () => {
    vi.spyOn(staffApi, 'listEmployees').mockRejectedValue(new ApiError({ status: 500, type: 'internal_error' }))
    await renderHome('owner')
    await screen.findByText('Funcionários ativos')
    expect(await within(stat('Funcionários ativos')).findByText('Não foi possível carregar agora')).toBeInTheDocument()
    expect(within(stat('Funcionários ativos')).getByText('—')).toBeInTheDocument()
    expect(await within(stat('Funções')).findByText('6')).toBeInTheDocument()
    expect(await within(stat('Cobertura da semana')).findByText('78%')).toBeInTheDocument()
    expect(screen.queryByText('Primeiros passos')).not.toBeInTheDocument()
    expect(actionLinks()).toHaveLength(5)
  })

  it('falha ao carregar o restaurante: erro com nova tentativa, nunca página em branco', async () => {
    const user = userEvent.setup()
    const me = vi.spyOn(workspaceApi, 'me').mockRejectedValueOnce(new ApiError({ status: 0, type: 'network' }))
    await renderHome('owner')
    expect(await screen.findByText('Não foi possível carregar')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'Início' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Tentar novamente' }))
    expect(await screen.findByText('Funcionários ativos')).toBeInTheDocument()
    expect(me).toHaveBeenCalledTimes(2)
  })
})

describe('HomePage — admin da plataforma', () => {
  it('explica o papel e leva aos restaurantes', async () => {
    await renderHome('admin')
    expect(screen.getByRole('heading', { level: 1, name: 'Início' })).toBeInTheDocument()
    expect(screen.getByText('Admin da plataforma')).toBeInTheDocument()
    expect(screen.getByText(/Gerencia restaurantes e donos\. Não pertence a nenhum restaurante\./)).toBeInTheDocument()
    expect(screen.getByText('Provisionar um restaurante novo já com o primeiro dono')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Abrir restaurantes' })).toHaveAttribute('href', '/plataforma/restaurantes')
    expect(screen.queryByText('Ações rápidas')).not.toBeInTheDocument()
    expect(screen.queryByText('Funcionários ativos')).not.toBeInTheDocument()
  })
})

describe('HomePage — funcionário', () => {
  it('mostra o próximo turno e os caminhos para a escala e a conta', async () => {
    vi.spyOn(scheduleApi, 'mySchedule').mockResolvedValue(
      mySchedule([
        shift('2026-11-20', '2026-11-20T18:00:00', '2026-11-21T01:00:00', { worked_minutes: 390 }),
        shift('2026-11-18', '2026-11-18T18:00:00', '2026-11-18T23:30:00'),
        shift('2026-11-19', '2026-11-19T18:00:00', '2026-11-19T23:30:00'),
      ]),
    )
    await renderHome('employee')
    expect(await screen.findByText('quinta-feira, 19 de novembro')).toBeInTheDocument()
    expect(screen.getByText('Funcionário')).toBeInTheDocument()
    expect(screen.getByText('18:00–23:30 · 5h')).toBeInTheDocument()
    expect(screen.getByText('Atendente · Centro')).toBeInTheDocument()
    // Uma chamada por unidade conhecida (rota por unidade, D-OWN do backend).
    expect(scheduleApi.mySchedule).toHaveBeenCalledWith(IDS.centro, '2026-11-18', '2026-12-03')
    expect(screen.getByRole('link', { name: 'Ver minha escala' })).toHaveAttribute('href', '/minha-escala')
    expect(screen.getByRole('link', { name: 'Minha conta' })).toHaveAttribute('href', '/configuracoes/conta')
    expect(screen.queryByText('Ações rápidas')).not.toBeInTheDocument()
    expect(screen.queryByText('Funcionários ativos')).not.toBeInTheDocument()
  })

  it('sem turno publicado diz isso e mantém os atalhos', async () => {
    vi.spyOn(scheduleApi, 'mySchedule').mockResolvedValue(mySchedule([shift('2026-11-18', '2026-11-18T18:00:00', '2026-11-18T23:30:00')]))
    await renderHome('employee')
    expect(await screen.findByText(/Nenhum turno publicado para você nos próximos 14 dias/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ver minha escala' })).toBeInTheDocument()
  })

  it('turno de função removida do catálogo não quebra o cartão', async () => {
    vi.spyOn(scheduleApi, 'mySchedule').mockResolvedValue(
      mySchedule([shift('2026-11-19', '2026-11-19T18:00:00', '2026-11-19T23:30:00', { job_function_name: null })]),
    )
    await renderHome('employee')
    expect(await screen.findByText('Função a confirmar com o gerente · Centro')).toBeInTheDocument()
  })

  it('erro ao carregar a escala: aviso com nova tentativa dentro do cartão', async () => {
    const user = userEvent.setup()
    const spy = vi
      .spyOn(scheduleApi, 'mySchedule')
      .mockRejectedValueOnce(new ApiError({ status: 500, type: 'internal_error' }))
      .mockResolvedValue(mySchedule([]))
    await renderHome('employee')
    expect(await screen.findByText('Não foi possível carregar a sua escala agora.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Tentar novamente' }))
    expect(await screen.findByText(/Nenhum turno publicado/)).toBeInTheDocument()
    expect(spy).toHaveBeenCalledTimes(2)
  })
})

describe('HomePage — modo live (dados previstos indisponíveis)', () => {
  beforeEach(() => {
    mutableEnv.apiMode = 'live'
  })

  /** `GET /me` sem unidade (restaurante novo ou login sem vínculo). */
  function meWithoutUnits(account: 'owner' | 'manager' | 'employee') {
    const ids = { owner: IDS.users.owner, manager: IDS.users.manager, employee: IDS.users.employee }
    vi.spyOn(workspaceApi, 'me').mockResolvedValue({
      user_id: ids[account],
      email: `${account}@bellavista.dev`,
      role: account,
      restaurant: { id: IDS.restaurant, name: 'Cantina Bella Vista' },
      units: [],
    })
  }

  it('dono sem unidade: explica e aponta Configurações → Unidades', async () => {
    meWithoutUnits('owner')
    await renderHome('owner')
    expect(await screen.findByText('Nenhuma unidade para mostrar')).toBeInTheDocument()
    expect(screen.getByText(/Crie a primeira unidade do restaurante/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ir para Configurações → Unidades' })).toHaveAttribute('href', '/configuracoes/unidades')
    // O que não depende de unidade continua disponível.
    expect(actionLinks().map(([label]) => label)).toEqual(['Convidar usuário', 'Configurar validações'])
    expect(screen.getByRole('heading', { level: 2, name: 'Módulos' })).toBeInTheDocument()
    expect(screen.queryByText('Funcionários ativos')).not.toBeInTheDocument()
  })

  it('dono: unidades do GET /me — números reais ficam, os do hub viram explicação', async () => {
    await renderHome('owner')
    await screen.findByText('Funcionários ativos')
    expect(await within(stat('Funcionários ativos')).findByText('10')).toBeInTheDocument()
    expect(await within(stat('Funções')).findByText('6')).toBeInTheDocument()
    expect(screen.getByText('Cantina Bella Vista')).toBeInTheDocument()
    expect(screen.queryByText('Cobertura da semana')).not.toBeInTheDocument()
    expect(
      await screen.findByText(/Cobertura e horas da semana aparecem aqui quando o hub de análise estiver disponível na API \(Stage 8\.2\)\./),
    ).toBeInTheDocument()
    expect(actionLinks()).toHaveLength(5)
  })

  it('gerente sem unidade visível: orientado a pedir ao dono', async () => {
    meWithoutUnits('manager')
    await renderHome('manager')
    expect(await screen.findByText('Nenhuma unidade visível para você')).toBeInTheDocument()
    expect(screen.getByText(/Peça ao dono para incluir você em uma unidade/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Configurações → Unidades/ })).not.toBeInTheDocument()
    expect(actionLinks().map(([label]) => label)).toEqual(['Convidar usuário'])
  })

  it('funcionário sem unidade: nenhuma consulta, e os atalhos continuam', async () => {
    meWithoutUnits('employee')
    const spy = vi.spyOn(scheduleApi, 'mySchedule')
    await renderHome('employee')
    expect(await screen.findByText('Nenhuma unidade visível para você')).toBeInTheDocument()
    expect(screen.getByText(/Nenhum turno publicado para você nos próximos 14 dias/)).toBeInTheDocument()
    expect(spy).not.toHaveBeenCalled()
    expect(screen.getByRole('link', { name: 'Ver minha escala' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Minha conta' })).toBeInTheDocument()
  })

  it('funcionária: consulta "minha escala" só na unidade do GET /me', async () => {
    const spy = vi.spyOn(scheduleApi, 'mySchedule')
    await renderHome('employee')
    await waitFor(() => expect(spy).toHaveBeenCalled())
    expect(new Set(spy.mock.calls.map(([unitId]) => unitId))).toEqual(new Set([IDS.centro]))
  })

  it('admin da plataforma não depende de nenhuma rota prevista', async () => {
    await renderHome('admin')
    expect(screen.getByRole('link', { name: 'Abrir restaurantes' })).toBeInTheDocument()
  })
})

describe('quickActions', () => {
  const all = () => true
  it('sem unidade em foco só sobram as ações do restaurante', () => {
    expect(quickActions(all, null).map((a) => a.id)).toEqual(['invite-user', 'validations'])
    expect(quickActions(all, 'u1').map((a) => a.to)).toEqual([
      '/u/u1/equipe/novo',
      '/u/u1/escalas',
      '/u/u1/calendario',
      '/configuracoes/usuarios',
      '/configuracoes/escala',
    ])
  })

  it('sem permissão não há atalho', () => {
    expect(quickActions(() => false, 'u1')).toEqual([])
    expect(quickActions((permission) => permission === 'view_schedule', 'u1').map((a) => a.id)).toEqual(['calendar'])
  })
})

describe('nextShift', () => {
  const shifts = [
    shift('2026-11-20', '2026-11-20T18:00:00', '2026-11-21T01:00:00'),
    shift('2026-11-19', '2026-11-19T18:00:00', '2026-11-19T23:30:00'),
  ]

  it('devolve o primeiro turno que ainda não terminou, mesmo fora de ordem', () => {
    expect(nextShift(shifts, '2026-11-19T14:00:00')?.operational_day).toBe('2026-11-19')
    // Em andamento ainda é "o próximo".
    expect(nextShift(shifts, '2026-11-19T20:00:00')?.operational_day).toBe('2026-11-19')
    expect(nextShift(shifts, '2026-11-19T23:30:00')?.operational_day).toBe('2026-11-20')
    // Madrugada do turno que cruzou a meia-noite.
    expect(nextShift(shifts, '2026-11-21T00:30:00')?.operational_day).toBe('2026-11-20')
  })

  it('sem turno futuro devolve nulo', () => {
    expect(nextShift(shifts, '2026-11-21T01:00:00')).toBeNull()
    expect(nextShift([], '2026-11-19T14:00:00')).toBeNull()
  })
})

// O contrato previsto que o início consome continua registrado com a Stage certa.
describe('rotas previstas usadas pelo início', () => {
  it('o hub aponta para a Stage do backend (minha escala já é real)', () => {
    expect(PLANNED.hub.stage).toBe('8.2')
    expect(PLANNED).not.toHaveProperty('mySchedule')
  })
})
