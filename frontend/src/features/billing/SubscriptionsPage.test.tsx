import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { today } from '@/shared/lib/datetime'
import { toast } from '@/shared/ui/misc'
import { spyOnTransport } from '@/test/helpers'
import { IDS, renderPage, setServerSubscription, type TestAccount } from '@/test/render'
import { SubscriptionsPage } from './SubscriptionsPage'

const DATES = { paid_through: '2099-01-20', billing_day: 21 }
const render = (as: TestAccount = 'admin') =>
  renderPage(<SubscriptionsPage />, { route: '/plataforma/assinaturas', path: '/plataforma/assinaturas', as, subscription: { dates: DATES } })

async function openDialog() {
  await render()
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Marcar pagamento de Cantina Bella Vista' }))
  return { user, dialog: await screen.findByRole('dialog', { name: 'Marcar pagamento' }) }
}
const path = (startsOn: string) => `/platform/subscriptions/${IDS.restaurant}/payments/${startsOn}`

afterEach(() => vi.restoreAllMocks())

describe('SubscriptionsPage', () => {
  it('lista cada restaurante com a situação, o valor e o próximo período', async () => {
    await render()
    const row = (await screen.findByRole('heading', { name: 'Cantina Bella Vista' })).closest('li') as HTMLElement
    expect(within(row).getByText('Em dia')).toBeInTheDocument()
    expect(within(row).getByText('Paga até 20/01/2099')).toBeInTheDocument()
    expect(row).toHaveTextContent(/2 unidades · R\$\s200,00 por mês · próximo período 21\/01 – 20\/02\/2099/)
  })

  it('marca o pagamento do período mostrado e a lista passa a mostrar o novo', async () => {
    const done = vi.spyOn(toast, 'success')
    const { user, dialog } = await openDialog()
    const spy = spyOnTransport()
    const amount = within(dialog).getByLabelText(/Valor recebido/)
    expect(amount).toHaveValue('200,00')
    await user.clear(amount)
    await user.type(amount, '1.150,50')
    await user.click(within(dialog).getByRole('button', { name: 'Marcar como pago' }))
    expect(await screen.findByText('Paga até 20/02/2099')).toBeInTheDocument()
    expect(spy.to(path('2099-01-21'), 'PUT')[0]?.body).toEqual({ amount: '1150.50', received_on: today() })
    expect(done).toHaveBeenCalledWith('Pagamento de Cantina Bella Vista marcado: pago até 20/02/2099.')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('valor ilegível é apontado no campo, sem chamar o servidor', async () => {
    const { user, dialog } = await openDialog()
    const spy = spyOnTransport()
    for (const bad of ['1.500', '0', 'abc']) {
      const amount = within(dialog).getByLabelText(/Valor recebido/)
      await user.clear(amount)
      await user.type(amount, bad)
      await user.click(within(dialog).getByRole('button', { name: 'Marcar como pago' }))
      expect(await within(dialog).findByText('Digite o valor em reais, como 150,00.'), bad).toBeInTheDocument()
    }
    expect(spy.requests.filter((r) => r.method === 'PUT')).toHaveLength(0)
  })

  it('outro pagamento entrou antes: não marca, diz qual é o período e espera a confirmação', async () => {
    const { user, dialog } = await openDialog()
    setServerSubscription({ paid_through: '2099-02-20', billing_day: 21 })
    const spy = spyOnTransport()
    await user.click(within(dialog).getByRole('button', { name: 'Marcar como pago' }))
    expect(await within(dialog).findByText('O período a pagar mudou')).toBeInTheDocument()
    expect(dialog).toHaveAccessibleDescription(/período que começa em 21\/02\/2099/)
    await user.click(within(dialog).getByRole('button', { name: 'Marcar como pago' }))
    await waitFor(() => expect(spy.to(path('2099-02-21'), 'PUT')).toHaveLength(1))
  })

  it('sem resposta do servidor, repetir manda o mesmo período', async () => {
    const { user, dialog } = await openDialog()
    const spy = spyOnTransport()
    spy.intercept((r) => {
      if (r.method === 'PUT') throw new TypeError('sem rede')
      return undefined
    })
    await user.click(within(dialog).getByRole('button', { name: 'Marcar como pago' }))
    expect(await within(dialog).findByText(/o período não é pago duas vezes/)).toBeInTheDocument()
    // O pagamento tinha entrado: a lista relida já mostra outro período, o diálogo não.
    setServerSubscription({ paid_through: '2099-02-20', billing_day: 21 })
    await user.click(within(dialog).getByRole('button', { name: 'Marcar como pago' }))
    await waitFor(() => expect(spy.to(path('2099-01-21'), 'PUT')).toHaveLength(2))
  })

  it.each(['owner', 'employee'] as const)('área restrita para o papel %s', async (as) => {
    await render(as)
    expect(await screen.findByText('Área restrita à administração da plataforma')).toBeInTheDocument()
  })
})
