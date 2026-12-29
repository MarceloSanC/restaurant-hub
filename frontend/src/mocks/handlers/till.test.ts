import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { TableOrder, TillOrder, TillSending } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { apiFailure, connectStoredSessionAuth, getDb } from '@/test/helpers'
import { IDS, installMock, loginAs } from '@/test/render'

/** ordering — a lista do caixa contra o contrato da Stage 11.5 do backend (`TillSubmission`). */
const at = (path: string, unit = IDS.centro) => `/units/${unit}${path}`
const id = (n: number) => `15000000-0000-4000-8000-${String(n).padStart(12, '0')}`
const list = () => apiFetch<TillOrder[]>(at('/till-orders'))
const find = async (n: number) => (await list()).find((o) => o.order_id === id(n))
const post = (n: number, action: string, body: unknown) => apiFetch<void>(at(`/till-orders/${id(n)}/${action}`), { method: 'POST', body })
const refusal = async (promise: Promise<unknown>) => {
  const { status, payload } = await apiFailure(promise)
  return [status, (payload as { code?: string }).code]
}
const stored = (n: number) => getDb().tillSubmissions.find((s) => s.order_id === id(n))!

beforeEach(async () => {
  installMock()
  connectStoredSessionAuth()
  await loginAs('employee')
})
afterEach(() => {
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('lista', () => {
  it('traz cada pedido com uma tarefa, do mais antigo para o mais novo; todo papel a lê na própria unidade', async () => {
    const tasks = (await list()).map((o) => [o.order_id, o.task])
    expect(tasks).toEqual([
      [id(6), 'type_order'],
      [id(7), null],
      [id(1), 'type_items'],
      [id(2), 'type_order'],
      [id(3), null],
      [id(4), 'remove_order'],
      [id(5), 'check_order'],
    ])
    for (const role of ['owner', 'manager', 'hr'] as const) {
      await loginAs(role)
      await expect(list()).resolves.toHaveLength(7)
    }
    await loginAs('employee')
    expect((await apiFailure(apiFetch(at('/till-orders', IDS.shopping)))).status).toBe(403)
  })

  it('o código é o do cadastro agora, e o item que ficou de fora vem marcado', async () => {
    expect(await find(1)).toMatchObject({
      table_name: '2',
      till_order_id: 'EM-4101',
      items: [
        { name: 'Suco de laranja', pos_code: null, left_out: true, total: '24.00' },
        { name: 'Refrigerante lata', pos_code: '301', left_out: false },
      ],
    })
  })

  it('o pendente sem problema só aparece cinco minutos depois da hora', async () => {
    stored(7).due_at = new Date().toISOString()
    expect(await find(7)).toBeUndefined()
  })
})

describe('envio', () => {
  it('diz se a unidade envia: chaves gravadas e unidade ligada a uma loja', async () => {
    const sending = () => apiFetch<TillSending>(at('/till-sending'))
    expect(await sending()).toEqual({ sends_orders: true })
    getDb().posConnections = []
    expect(await sending()).toEqual({ sends_orders: false })
    expect((await apiFailure(apiFetch(at('/till-sending', IDS.shopping)))).status).toBe(403)
  })
})

describe('ações', () => {
  it('segurar, digitar, marcar: o pedido sai do envio e depois da lista', async () => {
    const waiting = (await find(3))!
    await post(3, 'hold', { expected_version: waiting.version })
    const held = (await find(3))!
    expect(held).toMatchObject({ task: 'type_order', problem: 'held', next_attempt_at: null, version: waiting.version + 1 })
    await post(3, 'settle', { task: 'type_order', expected_version: held.version })
    expect(await find(3)).toBeUndefined()
  })

  it('conferido no caixa, os itens que ficaram de fora ainda faltam', async () => {
    await post(5, 'settle', { task: 'check_order', expected_version: 3 })
    expect(await find(5)).toMatchObject({ task: 'type_items', version: 4 })
    await post(5, 'settle', { task: 'type_items', expected_version: 4 })
    expect(await find(5)).toBeUndefined()
  })

  it('reenviado, volta a esperar com tudo', async () => {
    await post(5, 'resend', { expected_version: 3 })
    expect(await find(5)).toBeUndefined()
    expect(stored(5)).toMatchObject({ state: 'pending', attempts: 0, problem: null, left_out: [] })
  })

  it('recusas: versão velha, tarefa que não é a de agora, o que não espera e o que não parou', async () => {
    expect(await refusal(post(2, 'settle', { task: 'type_order', expected_version: 2 }))).toEqual([409, 'till_submission_conflict'])
    expect(await refusal(post(2, 'settle', { task: 'type_items', expected_version: 3 }))).toEqual([409, 'till_task_changed'])
    expect(await refusal(post(2, 'hold', { expected_version: 3 }))).toEqual([409, 'till_hold_refused'])
    expect(await refusal(post(3, 'resend', { expected_version: 9 }))).toEqual([409, 'till_resend_refused'])
    expect(await refusal(post(4, 'resend', { expected_version: 3 }))).toEqual([409, 'till_resend_refused'])
    expect(await refusal(post(99, 'hold', { expected_version: 1 }))).toEqual([404, 'till_submission_not_found'])
    expect((await apiFailure(post(2, 'settle', { task: 'nada', expected_version: 3 }))).status).toBe(422)
    expect((await apiFailure(post(2, 'hold', { expected_version: '3' }))).status).toBe(422)
  })

  it('pedido cancelado: antes de sair não vai; depois, falta cancelar lá', async () => {
    const cancel = (n: number, expected_version: number) =>
      apiFetch<TableOrder>(at(`/orders/${id(n)}`), { method: 'PATCH', body: { status: 'cancelled', expected_version } })
    await cancel(3, 2)
    expect(await find(3)).toBeUndefined()
    expect(stored(3).state).toBe('withdrawn')
    await cancel(5, 1)
    expect(await find(5)).toMatchObject({ task: 'remove_order', state: 'uncertain' })
    await post(5, 'settle', { task: 'remove_order', expected_version: 3 })
    expect(await find(5)).toBeUndefined()
  })
})
