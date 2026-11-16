import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/shared/api/errors'
import { renderPage, type TestAccount } from '@/test/render'
import { DEFAULT_SETTINGS, scheduleApi } from '@/entities/schedule'
import { isVersionConflict, joinMinutes, settingsSchema, splitMinutes, toFormValues, toSettings } from './form-model'
import { SchedulingSettingsPage } from './SchedulingSettingsPage'

// `env` mutável: cada teste escolhe o modo.
const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'mock' as 'mock' | 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

beforeEach(() => {
  envState.env.apiMode = 'mock'
})

type User = ReturnType<typeof userEvent.setup>

const render = (as: TestAccount = 'owner') =>
  renderPage(<SchedulingSettingsPage />, { route: '/configuracoes/escala', path: '/configuracoes/escala', as })

const restHours = () => screen.getByLabelText('Descanso mínimo: horas')
const saveButton = () => screen.getByRole('button', { name: 'Salvar configuração' })

async function retype(user: User, field: HTMLElement, value: string) {
  await user.clear(field)
  if (value) await user.type(field, value)
}

async function save(user: User) {
  await user.click(saveButton())
  await waitFor(() => expect(screen.getByText('Nenhuma alteração pendente.')).toBeInTheDocument())
}

describe('SchedulingSettingsPage — dono', () => {
  it('mostra o calendário, as políticas com modo e limites, e a regra fixa', async () => {
    await render()
    expect(await screen.findByLabelText(/primeiro dia da semana/i)).toHaveValue('monday')
    expect(screen.getByLabelText(/corte do dia/i)).toHaveValue('05:00')
    expect(restHours()).toHaveValue('11')
    expect(screen.getByLabelText('Descanso mínimo: minutos')).toHaveValue('0')
    expect(screen.getByLabelText('Teto diário: horas')).toHaveValue('10')
    expect(screen.getByLabelText('Teto semanal: horas')).toHaveValue('44')
    expect(screen.getByRole('switch', { name: 'Ativar: Sobreposição de turnos' })).toBeChecked()
    expect(screen.getByLabelText('Ao violar: Sobreposição de turnos')).toHaveValue('block')
    expect(screen.getByLabelText('Ao violar: Carga contratada')).toHaveValue('warn')
    expect(screen.getByLabelText(/apontar quando a pessoa ficar/i)).toHaveValue('excess')
    expect(screen.getByText('Sempre bloqueia')).toBeInTheDocument()
    expect(screen.getByText(/CLT art\. 66\)/, { selector: 'p' })).toBeInTheDocument()
    expect(screen.getByRole('switch', { name: /notificar a equipe por e-mail/i })).not.toBeChecked()
    expect(screen.getByText(/prévia · stage 4\.6/i)).toBeInTheDocument()
    expect(screen.getByText(/prévia com dados de demonstração/i)).toBeInTheDocument()
    expect(saveButton()).toBeDisabled()
  })

  it('salva limites em minutos inteiros, modo, calendário e notificação', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByLabelText(/primeiro dia da semana/i)
    await retype(user, restHours(), '12')
    await retype(user, screen.getByLabelText('Descanso mínimo: minutos'), '30')
    await user.selectOptions(screen.getByLabelText('Ao violar: Descanso entre jornadas'), 'block')
    await user.click(screen.getByRole('switch', { name: 'Ativar: Demanda excedida' }))
    expect(screen.getByLabelText('Ao violar: Demanda excedida')).toBeDisabled()
    await user.selectOptions(screen.getByLabelText(/apontar quando a pessoa ficar/i), 'both')
    await user.selectOptions(screen.getByLabelText(/primeiro dia da semana/i), 'sunday')
    expect(screen.getByText(/mudar o primeiro dia pode deixar dias sem escala/i)).toBeInTheDocument()
    await retype(user, screen.getByLabelText(/corte do dia/i), '04:30')
    expect(screen.getByText(/mudar o corte desloca a fronteira entre os dias/i)).toBeInTheDocument()
    await user.click(screen.getByRole('switch', { name: /notificar a equipe por e-mail/i }))
    expect(screen.getByText('Há alterações não salvas.')).toBeInTheDocument()
    await save(user)

    const stored = await scheduleApi.getSettings()
    expect(stored.version).toBe(2)
    expect(stored.calendar).toEqual({ week_start: 'sunday', day_cutoff: '04:30' })
    expect(stored.validation.min_rest_minutes).toBe(750)
    expect(stored.validation.rest_between_shifts).toEqual({ enabled: true, mode: 'block' })
    expect(stored.validation.over_coverage.enabled).toBe(false)
    expect(stored.validation.workload_direction).toBe('both')
    expect(stored.notify_on_publish).toBe(true)
    // O formulário volta limpo, já com o que foi gravado.
    expect(restHours()).toHaveValue('12')
    expect(saveButton()).toBeDisabled()
  })

  it('valida inteiros e faixas antes de enviar', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByLabelText(/primeiro dia da semana/i)
    await retype(user, screen.getByLabelText('Descanso mínimo: minutos'), '75')
    await retype(user, screen.getByLabelText('Teto diário: horas'), '0')
    await retype(user, screen.getByLabelText('Teto semanal: horas'), '200')
    await retype(user, screen.getByLabelText('Tolerância: horas'), '1,5')
    await user.click(saveButton())
    expect(await screen.findByText('Minutos: use um inteiro de 0 a 59.')).toBeInTheDocument()
    expect(screen.getByText('O mínimo é 1min.')).toBeInTheDocument()
    expect(screen.getByText('O máximo é 168h.')).toBeInTheDocument()
    expect(screen.getByText(/horas: use um número inteiro/i)).toBeInTheDocument()
    expect(screen.getByText(/há campos inválidos/i)).toBeInTheDocument()
    expect((await scheduleApi.getSettings()).version).toBe(1)
  })

  it('restaura os padrões das validações sem mexer no calendário, e descarta alterações', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByLabelText(/primeiro dia da semana/i)
    await retype(user, restHours(), '8')
    await user.click(screen.getByRole('switch', { name: 'Ativar: Sobreposição de turnos' }))
    await user.selectOptions(screen.getByLabelText(/primeiro dia da semana/i), 'wednesday')
    await save(user)

    await user.click(screen.getByRole('button', { name: 'Restaurar padrões' }))
    expect(restHours()).toHaveValue('11')
    expect(screen.getByRole('switch', { name: 'Ativar: Sobreposição de turnos' })).toBeChecked()
    expect(screen.getByLabelText(/primeiro dia da semana/i)).toHaveValue('wednesday')
    expect(screen.getByText('Há alterações não salvas.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Descartar alterações' }))
    expect(restHours()).toHaveValue('8')

    await user.click(screen.getByRole('button', { name: 'Restaurar padrões' }))
    await save(user)
    const stored = await scheduleApi.getSettings()
    expect(stored.validation).toEqual(DEFAULT_SETTINGS.validation)
    expect(stored.calendar.week_start).toBe('wednesday')
  })

  it('pede para recarregar quando outra pessoa salvou antes (409 version_conflict)', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByLabelText(/primeiro dia da semana/i)
    // Outra sessão grava a versão 2 enquanto esta tela ainda tem a 1.
    const current = await scheduleApi.getSettings()
    await scheduleApi.updateSettings({ ...toSettings(toFormValues(current)), notify_on_publish: true, expected_version: 1 })

    await retype(user, restHours(), '9')
    await user.click(saveButton())
    expect(await screen.findByText(/a configuração mudou enquanto você editava/i)).toBeInTheDocument()
    expect(saveButton()).toBeDisabled()
    expect((await scheduleApi.getSettings()).validation.min_rest_minutes).toBe(660)

    await user.click(screen.getByRole('button', { name: 'Recarregar configuração' }))
    await waitFor(() => expect(screen.getByRole('switch', { name: /notificar a equipe por e-mail/i })).toBeChecked())
    expect(restHours()).toHaveValue('11')
    expect(screen.queryByText(/a configuração mudou enquanto você editava/i)).not.toBeInTheDocument()
  })
})

describe('SchedulingSettingsPage — demais papéis', () => {
  it.each(['manager', 'hr'] as const)('%s vê a configuração em modo de leitura', async (account) => {
    await render(account)
    expect(await screen.findByText('Somente leitura')).toBeInTheDocument()
    expect(restHours()).toHaveValue('11')
    expect(restHours()).toBeDisabled()
    expect(screen.getByLabelText(/primeiro dia da semana/i)).toBeDisabled()
    expect(screen.getByRole('switch', { name: 'Ativar: Sobreposição de turnos' })).toBeDisabled()
    expect(screen.getByLabelText('Ao violar: Sobreposição de turnos')).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Salvar configuração' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Restaurar padrões' })).not.toBeInTheDocument()
  })

  it('funcionário não lê a configuração', async () => {
    await render('employee')
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})

describe('SchedulingSettingsPage — modo live (Stage 4.8 ainda não entregue)', () => {
  it('mostra o recurso como em desenvolvimento e os padrões em vigor, só para consulta', async () => {
    envState.env.apiMode = 'live'
    await render()
    expect(await screen.findByText('Recurso em desenvolvimento')).toBeInTheDocument()
    expect(screen.getByText(/stage 4\.8/i, { selector: 'strong' })).toBeInTheDocument()
    expect(screen.getByText(/regras em vigor hoje: os padrões do sistema/i)).toBeInTheDocument()
    expect(restHours()).toHaveValue('11')
    expect(restHours()).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Salvar configuração' })).not.toBeInTheDocument()
    expect(screen.queryByText(/prévia com dados de demonstração/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/^prévia/i)).not.toBeInTheDocument()
    expect(screen.getByText('Stage 4.6')).toBeInTheDocument()
  })
})

describe('form-model', () => {
  it('converte minutos ↔ horas + minutos sem perder nada', () => {
    expect(splitMinutes(2640)).toEqual({ hours: '44', minutes: '0' })
    expect(splitMinutes(750)).toEqual({ hours: '12', minutes: '30' })
    expect(joinMinutes({ hours: ' 12 ', minutes: '30' })).toBe(750)
    const { version: _version, ...withoutVersion } = DEFAULT_SETTINGS
    expect(toSettings(toFormValues(DEFAULT_SETTINGS))).toEqual(withoutVersion)
  })

  it('aceita os padrões e recusa corte fora de HH:MM', () => {
    const defaults = toFormValues(DEFAULT_SETTINGS)
    expect(settingsSchema.safeParse(defaults).success).toBe(true)
    expect(settingsSchema.safeParse({ ...defaults, day_cutoff: '24:00' }).success).toBe(false)
    expect(settingsSchema.safeParse({ ...defaults, min_rest: { hours: '', minutes: '0' } }).success).toBe(false)
    expect(settingsSchema.safeParse({ ...defaults, min_rest: { hours: '0', minutes: '0' } }).success).toBe(true)
  })

  it('reconhece só o 409 de versão como conflito de edição', () => {
    const conflict = (payload: unknown) => new ApiError({ status: 409, type: 'scheduling_error', payload })
    expect(isVersionConflict(conflict({ code: 'version_conflict' }))).toBe(true)
    expect(isVersionConflict(conflict({ code: 'period_taken' }))).toBe(false)
    expect(isVersionConflict(conflict('texto'))).toBe(false)
    expect(isVersionConflict(new ApiError({ status: 500, type: 'internal_error' }))).toBe(false)
    expect(isVersionConflict(new Error('x'))).toBe(false)
  })
})
