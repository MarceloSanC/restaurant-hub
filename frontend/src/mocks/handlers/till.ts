import type { TillOrder, TillSending, TillTask } from '@/shared/api/schema'
import { compareBytes } from '@/shared/lib/utils'
import { actorOf, authorize, tenantOf } from '../auth'
import { getDb, type MockTableOrder, type MockTillSubmission } from '../db'
import { conflict, invalidRequest, noContent, notFound, ok, str, type MockRequest, type MockRouter } from '../http'
import { exact, reais, strictInt } from './ordering'

/**
 * ordering — a lista do caixa (Stage 11.5 do backend, ADR 11.5.0001), toda com `operate_ordering`. O comando
 * que envia os pedidos não roda aqui e o pedido novo não entra na lista: os da semente mostram cada situação,
 * e o reenviado só espera. `till-sending` responde pela ligação com o PDV gravada no mock.
 */
const clash = (code: string, detail: string) => conflict('ordering_error', detail, { code })
const TASKS: readonly TillTask[] = ['type_order', 'type_items', 'check_order', 'remove_order']
const OVERDUE_MS = 5 * 60_000

function taskOf(submission: MockTillSubmission, cancelled: boolean): TillTask | null {
  const { state, settled_task: done } = submission
  if (cancelled) return ['sent', 'by_hand', 'uncertain'].includes(state) && done !== 'remove_order' ? 'remove_order' : null
  if (state === 'failed') return 'type_order'
  if (state === 'uncertain') return 'check_order'
  return state === 'sent' && submission.left_out.length > 0 && done !== 'type_items' ? 'type_items' : null
}

function needsAttention(submission: MockTillSubmission, cancelled: boolean): boolean {
  if (taskOf(submission, cancelled) !== null) return true
  if (cancelled || submission.due_at === null) return false
  const retrying = submission.state === 'pending' && submission.problem !== null
  return retrying || Date.parse(submission.due_at) + OVERDUE_MS <= Date.now()
}

function toTillOrder(submission: MockTillSubmission, order: MockTableOrder): TillOrder {
  const db = getDb()
  return {
    order_id: order.order_id,
    service_id: order.service_id,
    table_name: db.diningTables.find((t) => t.table_id === order.table_id)?.name ?? '',
    placed_at: order.placed_at,
    order_status: order.status,
    items: order.items.map((item, index) => ({
      name: item.name,
      pos_code: db.products.find((p) => p.id === item.product_id)?.pos_code ?? null,
      unit_price: reais(item.unit_price),
      quantity: item.quantity,
      total: reais(item.unit_price * item.quantity),
      left_out: submission.left_out.includes(index + 1),
    })),
    total: reais(order.items.reduce((sum, item) => sum + item.unit_price * item.quantity, 0)),
    state: submission.state,
    task: taskOf(submission, order.status === 'cancelled'),
    problem: submission.problem,
    attempts: submission.attempts,
    next_attempt_at: submission.state === 'pending' ? submission.due_at : null,
    till_order_id: submission.till_order_id,
    version: submission.version,
  }
}

export function registerTillHandlers(router: MockRouter): void {
  const orderOf = (submission: MockTillSubmission) => getDb().tableOrders.find((o) => o.order_id === submission.order_id)
  const allow = (req: MockRequest) => authorize(actorOf(req), 'operate_ordering', req.params.unitId ?? '')

  /** O envio na versão que a pessoa viu, e se o pedido está cancelado agora. */
  function seen(req: MockRequest, expected: number) {
    const submission = getDb().tillSubmissions.find((s) => s.order_id === req.params.orderId && s.unit_id === req.params.unitId)
    if (!submission) {
      throw notFound('ordering_error', `pedido sem envio ao caixa: '${req.params.orderId}'`, { code: 'till_submission_not_found' })
    }
    if (submission.version !== expected) throw clash('till_submission_conflict', 'o envio deste pedido mudou; atualize a lista do caixa')
    return { submission, cancelled: orderOf(submission)?.status === 'cancelled' }
  }
  const save = (submission: MockTillSubmission, changes: Partial<MockTillSubmission>) => {
    Object.assign(submission, { due_at: null, ...changes, version: submission.version + 1 })
    return noContent()
  }

  router.get('/units/:unitId/till-orders', (req) => {
    allow(req)
    const open = getDb()
      .tillSubmissions.filter((s) => s.unit_id === req.params.unitId)
      .flatMap((submission) => {
        const order = orderOf(submission)
        return order && needsAttention(submission, order.status === 'cancelled') ? [toTillOrder(submission, order)] : []
      })
    return ok(open.sort((a, b) => a.placed_at.localeCompare(b.placed_at) || compareBytes(a.order_id, b.order_id)))
  })

  router.get('/units/:unitId/till-sending', (req) => {
    allow(req)
    const tenant_id = tenantOf(actorOf(req))
    const db = getDb()
    const linked = db.shopLinks.some((link) => link.tenant_id === tenant_id && link.unit_id === req.params.unitId)
    return ok({ sends_orders: linked && db.posConnections.some((c) => c.tenant_id === tenant_id) } satisfies TillSending)
  })

  router.post('/units/:unitId/till-orders/:orderId/hold', (req) => {
    const expected = strictInt(exact(req.body, ['expected_version']), 'expected_version')
    allow(req)
    const { submission, cancelled } = seen(req, expected)
    if (cancelled || submission.state !== 'pending') {
      throw clash('till_hold_refused', 'este pedido não espera mais o envio; atualize a lista do caixa')
    }
    return save(submission, { state: 'failed', problem: 'held' })
  })

  router.post('/units/:unitId/till-orders/:orderId/settle', (req) => {
    const body = exact(req.body, ['task', 'expected_version'])
    const task = TASKS.find((t) => t === str(body, 'task'))
    const expected = strictInt(body, 'expected_version')
    if (!task) throw invalidRequest()
    allow(req)
    const { submission, cancelled } = seen(req, expected)
    if (task !== taskOf(submission, cancelled)) {
      throw clash('till_task_changed', `não é '${task}' o que falta neste pedido; atualize a lista do caixa`)
    }
    if (task === 'check_order' && submission.left_out.length > 0) {
      return save(submission, { state: 'sent', problem: 'no_pos_code', settled_task: task })
    }
    const whole = task === 'type_order' || task === 'check_order'
    return save(submission, { state: whole ? 'by_hand' : submission.state, settled_task: task })
  })

  router.post('/units/:unitId/till-orders/:orderId/resend', (req) => {
    const expected = strictInt(exact(req.body, ['expected_version']), 'expected_version')
    allow(req)
    const { submission, cancelled } = seen(req, expected)
    if (cancelled || !['uncertain', 'failed'].includes(submission.state)) {
      throw clash('till_resend_refused', 'este pedido não pode ser reenviado ao caixa; atualize a lista do caixa')
    }
    return save(submission, { state: 'pending', due_at: new Date().toISOString(), attempts: 0, problem: null, left_out: [] })
  })
}
