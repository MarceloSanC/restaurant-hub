import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/shared/api/errors'
import { env } from '@/shared/config/env'
import { toast, Toaster } from '@/shared/ui/misc'
import { apiFetch } from '@/shared/api/client'
import { summarizeHub, useHubOverview } from '@/entities/hub'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { timeclockApi } from './api'
import { TimeclockSettingsPage } from './TimeclockSettingsPage'

const mutableEnv = env as { apiMode: 'live' | 'mock' }

function renderSettings(options: { as?: TestAccount; scenario?: 'nominal' | 'empty' } = {}) {
  return renderPage(
    <>
      <TimeclockSettingsPage />
      <Toaster theme="light" />
    </>,
    { route: '/configuracoes/ponto', path: '/configuracoes/ponto', as: options.as ?? 'owner', scenario: options.scenario },
  )
}

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  mutableEnv.apiMode = 'mock'
  // O sonner guarda os toasts num store global e os reapresenta a cada Toaster novo.
  toast.getToasts().forEach((t) => toast.dismiss(t.id))
})

describe('TimeclockSettingsPage', () => {
  it('mostra a conexão com o relógio e as tolerâncias gravadas', async () => {
    await renderSettings()
    expect(await screen.findByRole('heading', { level: 2, name: 'Conexão com o Control iD' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 2, name: 'Tolerâncias e sincronização' })).toBeInTheDocument()
    // O `h1` é do layout de configurações, não desta seção.
    expect(screen.queryByRole('heading', { level: 1 })).not.toBeInTheDocument()
    expect(screen.getByText('Conectado')).toBeInTheDocument()
    expect(screen.getByText('iDFace — Centro')).toBeInTheDocument()
    expect(screen.getByText(/spike da Stage 7\.1/)).toBeInTheDocument()
    expect(screen.getByLabelText(/Tolerância de atraso/)).toHaveValue(10)
    expect(screen.getByLabelText(/Tolerância de saída antecipada/)).toHaveValue(10)
    expect(screen.getByRole('switch', { name: 'Sincronizar automaticamente' })).toBeChecked()
    // Nada mudou ainda: salvar fica indisponível.
    expect(screen.getByRole('button', { name: 'Salvar tolerâncias' })).toBeDisabled()
  })

  it('o dono salva tolerâncias e sincronização automática, e o servidor passa a devolvê-las', async () => {
    const user = userEvent.setup()
    await renderSettings()
    const late = await screen.findByLabelText(/Tolerância de atraso/)
    await user.clear(late)
    await user.type(late, '15')
    await user.click(screen.getByRole('switch', { name: 'Sincronizar automaticamente' }))
    await user.click(screen.getByRole('button', { name: 'Salvar tolerâncias' }))

    expect(await screen.findByText('Tolerâncias do ponto salvas.')).toBeInTheDocument()
    await expect(timeclockApi.getSettings()).resolves.toMatchObject({
      late_tolerance_minutes: 15,
      early_leave_tolerance_minutes: 10,
      auto_sync: false,
      connected: true,
    })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Salvar tolerâncias' })).toBeDisabled())
    expect(screen.getByLabelText(/Tolerância de atraso/)).toHaveValue(15)
  })

  it('salvar tolerâncias reclassifica os atrasos também no hub', async () => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 10, 19, 14, 0, 0) })
    function HubProbe() {
      const { data } = useHubOverview(IDS.centro, '2026-11-16', '2026-11-22')
      return <output aria-label="Atrasos no hub">{data ? summarizeHub(data).attendance.late : 'carregando'}</output>
    }
    const user = userEvent.setup()
    await renderPage(
      <>
        <TimeclockSettingsPage />
        <HubProbe />
      </>,
      { route: '/configuracoes/ponto', path: '/configuracoes/ponto', as: 'owner' },
    )
    const late = await screen.findByLabelText(/Tolerância de atraso/)
    await apiFetch(`/units/${IDS.centro}/time-records/sync`, { method: 'POST' })
    // Com 120 min de tolerância, o único atraso da semana passa a contar como pontual.
    await user.clear(late)
    await user.type(late, '120')
    await user.click(screen.getByRole('button', { name: 'Salvar tolerâncias' }))
    await waitFor(() => expect(screen.getByLabelText('Atrasos no hub')).toHaveTextContent('0'))
    await user.clear(screen.getByLabelText(/Tolerância de atraso/))
    await user.type(screen.getByLabelText(/Tolerância de atraso/), '10')
    await user.click(screen.getByRole('button', { name: 'Salvar tolerâncias' }))
    await waitFor(() => expect(screen.getByLabelText('Atrasos no hub')).toHaveTextContent('1'))
  })

  it('valida os limites no cliente antes de chamar o servidor', async () => {
    const user = userEvent.setup()
    const update = vi.spyOn(timeclockApi, 'updateSettings')
    await renderSettings()
    const late = await screen.findByLabelText(/Tolerância de atraso/)
    const early = screen.getByLabelText(/Tolerância de saída antecipada/)

    await user.clear(late)
    await user.type(late, '121')
    await user.clear(early)
    await user.click(screen.getByRole('button', { name: 'Salvar tolerâncias' }))
    expect(await screen.findByText('A tolerância pode ter no máximo 120 minutos.')).toBeInTheDocument()
    expect(screen.getByText('Informe os minutos (0 para não tolerar).')).toBeInTheDocument()

    await user.clear(late)
    await user.type(late, '7.5')
    await user.type(early, '-1')
    await user.click(screen.getByRole('button', { name: 'Salvar tolerâncias' }))
    expect(await screen.findByText('Use minutos inteiros, sem casas decimais.')).toBeInTheDocument()
    expect(screen.getByText('A tolerância não pode ser negativa.')).toBeInTheDocument()
    expect(update).not.toHaveBeenCalled()
  })

  it('erro do servidor ao salvar aparece no formulário', async () => {
    const user = userEvent.setup()
    vi.spyOn(timeclockApi, 'updateSettings').mockRejectedValueOnce(
      new ApiError({ status: 422, type: 'domain_error', detail: 'tolerância de ponto inválida: o atraso deve ser um inteiro de 0 a 120 minutos' }),
    )
    await renderSettings()
    const late = await screen.findByLabelText(/Tolerância de atraso/)
    await user.clear(late)
    await user.type(late, '20')
    await user.click(screen.getByRole('button', { name: 'Salvar tolerâncias' }))
    expect(await screen.findByText(/Não foi possível salvar\. Tolerância de ponto inválida/)).toBeInTheDocument()
  })

  it('quem não é dono só consulta', async () => {
    await renderSettings({ as: 'manager' })
    expect(await screen.findByText('Somente o dono altera estas regras')).toBeInTheDocument()
    expect(screen.getByLabelText(/Tolerância de atraso/)).toBeDisabled()
    expect(screen.getByLabelText(/Tolerância de saída antecipada/)).toBeDisabled()
    expect(screen.getByRole('switch', { name: 'Sincronizar automaticamente' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Salvar tolerâncias' })).not.toBeInTheDocument()
  })

  it('restaurante sem relógio conectado explica a consequência', async () => {
    await renderSettings({ scenario: 'empty' })
    expect(await screen.findByText('Não conectado')).toBeInTheDocument()
    expect(screen.getByText('Nenhum relógio vinculado')).toBeInTheDocument()
    expect(screen.getByText(/Sem relógio conectado, a sincronização não traz marcações/)).toBeInTheDocument()
    expect(screen.getByRole('switch', { name: 'Sincronizar automaticamente' })).not.toBeChecked()
  })

  it('funcionário recebe acesso negado do servidor', async () => {
    await renderSettings({ as: 'employee' })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })

  it('modo live: a seção vira "Recurso em desenvolvimento" com a Stage', async () => {
    mutableEnv.apiMode = 'live'
    await renderSettings()
    expect(await screen.findByText('Recurso em desenvolvimento')).toBeInTheDocument()
    expect(screen.getByText('Stage 7.2')).toBeInTheDocument()
    expect(screen.queryByLabelText(/Tolerância de atraso/)).not.toBeInTheDocument()
  })
})
