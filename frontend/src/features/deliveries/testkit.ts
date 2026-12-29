import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { getTransport, setTransport } from '@/shared/api/transport'
import { getDb } from '@/test/helpers'

export const RUN = { finished: runId(1), enRoute: runId(2), planned: runId(3) }
function runId(n: number) {
  return `18000000-0000-4000-8000-00000000000${n}`
}
export const deliveryId = (n: number) => `17000000-0000-4000-8000-00000000000${n}`
export const courierId = (n: number) => `16000000-0000-4000-8000-00000000000${n}`

export const deliveryIn = (n: number) => {
  const found = getDb().deliveries.find((delivery) => delivery.delivery_id === deliveryId(n))
  if (!found) throw new Error(`entrega ${n} fora da semente`)
  return found
}
export const runIn = (id: string) => {
  const found = getDb().deliveryRuns.find((run) => run.run_id === id)
  if (!found) throw new Error('saída fora da semente')
  return found
}

/** O servidor grava o próximo cadastro, e só a resposta não chega. */
export function loseNextAnswer() {
  const real = getTransport()
  let lost = false
  setTransport(async (request) => {
    const response = await real(request)
    if (request.method !== 'POST' || lost) return response
    lost = true
    throw new TypeError('sem rede')
  })
}

export type User = ReturnType<typeof userEvent.setup>
export const press = async (user: User, name: string | RegExp) => user.click(await screen.findByRole('button', { name }))
export const dialog = () => screen.findByRole('dialog')
export const confirm = async (user: User, label: string) => {
  const box = await screen.findByRole('alertdialog')
  await user.click(within(box).getByRole('button', { name: label }))
}
export const headings = (list: string) => within(screen.getByRole('list', { name: list })).getAllByRole('heading').map((h) => h.textContent)
