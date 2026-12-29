import { screen, waitFor, within } from '@testing-library/react'
import userEvent, { type UserEvent } from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { AutofillPreview, PublishScheduleRequest } from '@/shared/api/schema'
import { combine } from '@/shared/lib/datetime'
import { scheduleApi } from '@/entities/schedule'
import { spyOnTransport, type TransportSpy } from '@/test/helpers'
import { renderPage } from '@/test/render'
import { SchedulePage } from '../SchedulePage'
import { attachSession, base, CURRENT, employeeId, seedWeek, UNIT } from '../test-utils'

// Modo LIVE: a rota é real desde a Stage 5.2 do backend; marcada como prevista, falharia aqui.
const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const MONDAY = seedWeek(0)
const SLOW = { timeout: 10000 }
const previewPath = (request: { url: string }) => request.url.endsWith('/autofill-preview')
const publishButton = () => screen.getByRole('button', { name: 'Publicar escala' })

/** Abre a tela e o diálogo; `answer` troca a resposta da prévia pela de cada teste. */
async function openDialog(answer?: (demandId: string) => AutofillPreview): Promise<{ user: UserEvent; spy: TransportSpy; dialog: HTMLElement }> {
  await renderPage(<SchedulePage />, { route: `${base}/escala?view=day&date=${MONDAY}`, path: '/u/:unitId/escala', as: 'manager' })
  await screen.findByRole('region', { name: 'Publicação' })
  const spy = spyOnTransport()
  if (answer) {
    attachSession()
    const schedule = await scheduleApi.get(UNIT, CURRENT)
    const demandId = schedule.bands.find((b) => b.operational_day === MONDAY)!.demands[0]!.demand_id
    spy.intercept((request) => (previewPath(request) ? { status: 200, body: answer(demandId) } : undefined))
  }
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'Preencher automaticamente' }))
  return { user, spy, dialog: await screen.findByRole('dialog', { name: 'Preencher automaticamente' }) }
}

describe('Preencher automaticamente', () => {
  it('aplicar e publicar manda as operações da prévia como vieram, sobre a mesma versão', async () => {
    const { user, spy, dialog } = await openDialog()
    await within(dialog).findByRole('region', { name: 'Alocações propostas' })
    expect(within(dialog).queryByText(/prévia com dados|em desenvolvimento/i)).not.toBeInTheDocument()
    attachSession()
    // O mock gera ids novos a cada prévia: a resposta comparada tem de ser a que a tela recebeu.
    const proposal = await scheduleApi.autofillPreview(UNIT, CURRENT, 7)
    await user.click(within(dialog).getByRole('button', { name: 'Aplicar proposta' }))
    await waitFor(() => expect(publishButton()).toBeEnabled(), SLOW)
    await user.click(publishButton())
    // Cada operação sobe uma versão.
    expect(await screen.findByText(new RegExp(`^Versão ${7 + proposal.operations.length}\\.`), undefined, SLOW)).toBeInTheDocument()
    const sent = spy.requests.find((r) => r.url.endsWith('/publications'))?.body as PublishScheduleRequest
    const withoutId = (operations: PublishScheduleRequest['operations']) => operations.map((o) => ({ ...o, assignment_id: null }))
    expect(withoutId(sent.operations)).toEqual(withoutId(proposal.operations))
    expect(sent).toMatchObject({ expected_version: 7, acknowledgements: [] })
  })

  it('diz por que cada vaga continua descoberta e o que impede cada pessoa', async () => {
    const { user, dialog } = await openDialog((demandId) => ({
      operations: [],
      unfilled: [
        {
          demand_id: demandId,
          missing: 2,
          reason: 'holders_impeded',
          impediments: [
            { employee_id: employeeId(1), already_in_band: true, policies: [] },
            { employee_id: employeeId(5), already_in_band: false, policies: ['unavailability', 'workload'] },
          ],
        },
        { demand_id: demandId, missing: 1, reason: 'no_active_holder', impediments: [] },
        { demand_id: demandId, missing: 1, reason: 'holders_impeded', impediments: [] },
      ],
      fairness: [
        { employee_id: employeeId(1), display_name: 'Ana Souza', proposed_minutes: 1800, contracted_minutes: 2640, weekend_shifts: 2 },
        { employee_id: employeeId(5), display_name: 'Elaine Prado', proposed_minutes: 0, contracted_minutes: null, weekend_shifts: 0 },
      ],
    }))
    const open = await within(dialog).findByRole('region', { name: 'Vagas sem solução' })
    expect(open).toHaveTextContent('Vagas que continuam descobertas (4)')
    expect(open).toHaveTextContent('2 vagas: quem tem a função não pode cobrir este turno')
    expect(open).toHaveTextContent('1 vaga: ninguém ativo na unidade tem esta função')
    expect(open).toHaveTextContent('1 vaga: todos os que têm a função já estão neste turno')
    await user.click(within(open).getByText('Ver o motivo de 2 pessoas'))
    expect(within(open).getByText('Ana Souza').closest('li')).toHaveTextContent('Ana Souza já está em outra função deste turno')
    expect(within(open).getByText('Elaine Prado').closest('li')).toHaveTextContent('Elaine Prado está indisponível; passaria da carga contratada')
    expect(within(dialog).getByRole('button', { name: 'Aplicar proposta' })).toBeDisabled()
  })

  it('proposta acima do teto do lote entra em partes: as 500 primeiras agora', async () => {
    const { user, spy, dialog } = await openDialog((demandId) => ({
      operations: Array.from({ length: 501 }, (_, i) => ({
        op: 'assign_employee' as const,
        assignment_id: `proposta-${i}`,
        demand_id: demandId,
        employee_id: employeeId(1),
        counts_toward_workload: true,
      })),
      unfilled: [],
      fairness: [],
    }))
    expect(await within(dialog).findByText('Esta proposta entra em partes: 500 alocações por vez')).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Aplicar as 500 primeiras' }))
    await waitFor(() => expect(spy.requests.some((r) => r.url.endsWith('/evaluations'))).toBe(true), SLOW)
    const { operations } = spy.requests.find((r) => r.url.endsWith('/evaluations'))?.body as PublishScheduleRequest
    expect(operations).toHaveLength(500)
    expect(operations[499]).toMatchObject({ assignment_id: 'proposta-499' })
  })

  it('escala alterada por outra pessoa: recarrega e gera a proposta sobre a versão nova', async () => {
    await renderPage(<SchedulePage />, { route: `${base}/escala?view=day&date=${MONDAY}`, path: '/u/:unitId/escala', as: 'manager' })
    await screen.findByRole('region', { name: 'Publicação' })
    attachSession()
    await scheduleApi.publish(UNIT, CURRENT, {
      expected_version: 7,
      operations: [{ op: 'enable_band', band_id: 'por-fora', start: combine(MONDAY, '06:00'), end: combine(MONDAY, '09:00'), break_minutes: 0 }],
      acknowledgements: [],
    })
    const spy = spyOnTransport()
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Preencher automaticamente' }))
    const dialog = await screen.findByRole('dialog', { name: 'Preencher automaticamente' })
    await user.click(await within(dialog).findByRole('button', { name: 'Recarregar a escala' }))
    expect(await within(dialog).findByRole('region', { name: 'Alocações propostas' }, SLOW)).toBeInTheDocument()
    expect(spy.requests.filter(previewPath).map((r) => r.body)).toEqual([{ expected_version: 7 }, { expected_version: 8 }])
  })
})
