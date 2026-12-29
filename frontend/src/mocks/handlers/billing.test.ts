import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { Charge, Subscription } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { addDays, today } from '@/shared/lib/datetime'
import { apiFailure, connectStoredSessionAuth } from '@/test/helpers'
import { IDS, installMock, loginAs, setServerSubscription } from '@/test/render'

/** Assinatura contra o contrato das Stages 13.2 a 13.4 do backend. */
const read = () => apiFetch<Subscription>('/subscription')
const pay = (startsOn: string, amount = '200.00', receivedOn = today()) =>
  apiFetch<Subscription>(`/platform/subscriptions/${IDS.restaurant}/payments/${startsOn}`, {
    method: 'PUT',
    body: { amount, received_on: receivedOn },
  })
const charge = (payer: Record<string, string> = {}) =>
  apiFetch<Charge>('/subscription/charges', {
    method: 'POST',
    body: { method: 'pix', payer: { name: 'Cantina Ltda', tax_id: '12.345.678/0001-95', email: 'dono@cantina.com', ...payer } },
  })

beforeEach(() => {
  connectStoredSessionAuth()
  installMock()
})
afterEach(() => {
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('GET /subscription', () => {
  it('só o dono lê a do restaurante; só o admin lê todas', async () => {
    for (const role of ['manager', 'hr', 'employee', 'admin'] as const) {
      await loginAs(role)
      expect(await apiFailure(read())).toMatchObject({ status: 403 })
    }
    await expect(apiFetch<Subscription[]>('/platform/subscriptions')).resolves.toHaveLength(1)
    await loginAs('owner')
    await expect(read()).resolves.toMatchObject({ status: 'active', unit_count: 2, unit_price: '100.00', monthly_amount: '200.00' })
    expect(await apiFailure(apiFetch('/platform/subscriptions'))).toMatchObject({ status: 403 })
  })

  it('o estado sai das datas, na fronteira da tolerância de 7 dias', async () => {
    await loginAs('owner')
    const at = async (days: number) => {
      setServerSubscription({ paid_through: addDays(today(), days), billing_day: 1 })
      return read()
    }
    await expect(at(0)).resolves.toMatchObject({ status: 'active', read_only: false, read_only_from: null })
    await expect(at(-1)).resolves.toMatchObject({ status: 'overdue', read_only: false, read_only_from: addDays(today(), 7) })
    await expect(at(-7)).resolves.toMatchObject({ status: 'overdue', suspends_on: addDays(today(), 1) })
    await expect(at(-8)).resolves.toMatchObject({ status: 'suspended', read_only: true, read_only_from: null })
  })

  it('sem linha gravada, é teste sem prazo', async () => {
    installMock('empty')
    await loginAs('owner')
    await expect(read()).resolves.toMatchObject({ status: 'trial', trial_ends_on: null, next_period: { starts_on: today() } })
  })
})

describe('só consulta', () => {
  it('suspenso, recusa toda gravação e deixa ler, pagar e sair', async () => {
    setServerSubscription({ paid_through: addDays(today(), -30), billing_day: 1 })
    await loginAs('manager')
    await expect(apiFetch('/job-functions')).resolves.toBeDefined()
    expect(await apiFailure(apiFetch('/job-functions', { method: 'POST', body: { name: 'Copa' } }))).toMatchObject({
      status: 403,
      type: 'billing_error',
      isReadOnly: true,
    })
    await loginAs('owner')
    await expect(charge()).resolves.toMatchObject({ status: 'open' })
    // Pago, volta na requisição seguinte.
    await loginAs('admin')
    await pay(today())
    await loginAs('owner')
    await expect(apiFetch('/job-functions', { method: 'POST', body: { name: 'Copa' } })).resolves.toBeDefined()
  })
})

describe('cobrança e pagamento', () => {
  it('recusa sem provedor, sem valor e com pagador fora da forma', async () => {
    await loginAs('owner')
    expect(await apiFailure(charge({ tax_id: '123' }))).toMatchObject({ status: 422, payload: { code: 'invalid_payer' } })
    setServerSubscription({}, { unit_price: null })
    expect(await apiFailure(charge())).toMatchObject({ status: 409, payload: { code: 'monthly_amount_not_defined' } })
    setServerSubscription({}, { online_payment: false })
    expect(await apiFailure(charge())).toMatchObject({ status: 409, payload: { code: 'online_payment_not_configured' } })
  })

  it('paga só o próximo período, com valor positivo e recebimento até hoje', async () => {
    setServerSubscription({ paid_through: '2099-01-30', billing_day: 31 })
    await loginAs('admin')
    expect(await apiFailure(pay('2099-02-01'))).toMatchObject({
      status: 409,
      payload: { code: 'not_the_next_period', expected_period_starts_on: '2099-01-31' },
    })
    expect(await apiFailure(pay('2099-01-31', '0'))).toMatchObject({ status: 422, payload: { code: 'invalid_money' } })
    expect(await apiFailure(pay('2099-01-31', '1', addDays(today(), 1)))).toMatchObject({ payload: { code: 'invalid_receipt' } })
    // Dia 31 num mês de 28: o período vai até a véspera do último dia, e o seguinte volta ao 31.
    await expect(pay('2099-01-31')).resolves.toMatchObject({ paid_through: '2099-02-27', next_period: { starts_on: '2099-02-28', ends_on: '2099-03-30' } })
  })
})
