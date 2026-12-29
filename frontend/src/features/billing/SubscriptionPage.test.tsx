import { render as renderDom, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { TransportResponse } from '@/shared/api/transport'
import { addDays, today } from '@/shared/lib/datetime'
import { spyOnTransport } from '@/test/helpers'
import { installMock, loginAs, Providers, renderPage, setServerSubscription, type TestAccount } from '@/test/render'
import { SubscriptionPage } from './SubscriptionPage'

type Server = NonNullable<Parameters<typeof renderPage>[1]>['subscription']

const render = (subscription?: Server, as: TestAccount = 'owner') =>
  renderPage(<SubscriptionPage />, { route: '/configuracoes/assinatura', path: '/configuracoes/assinatura', as, subscription })

const problem = (status: number, code: string, detail = 'motivo do servidor') => ({
  status,
  body: { type: 'billing_error', code, detail },
})
const opened = (over: Record<string, unknown> = {}): TransportResponse => ({
  status: 200,
  body: { status: 'open', method: 'pix', amount: '200.00', due_on: '2099-01-10', payment_page_url: 'https://pagar.exemplo/abc', ...over },
})

/** Abre o diálogo e pede a cobrança; `answers` são as respostas do servidor, na ordem. */
async function askCharge(...answers: TransportResponse[]) {
  await render()
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Pagar o próximo período' }))
  const spy = spyOnTransport()
  if (answers.length) spy.intercept((r) => (r.url.endsWith('/subscription/charges') ? answers.shift() : undefined))
  const dialog = await screen.findByRole('dialog', { name: 'Pagar a assinatura' })
  await user.type(within(dialog).getByLabelText(/Nome ou razão social/), 'Cantina Ltda')
  await user.type(within(dialog).getByLabelText(/CPF ou CNPJ/), '12.345.678/0001-95')
  await user.click(within(dialog).getByRole('button', { name: 'Continuar para o pagamento' }))
  return { user, spy }
}

describe('SubscriptionPage', () => {
  it('mostra a situação, o próximo período e o valor por unidade', async () => {
    await render({ dates: { paid_through: '2099-01-20', billing_day: 21 } })
    expect(await screen.findByText('Em dia')).toBeInTheDocument()
    expect(screen.getByText('Paga até 20/01/2099')).toBeInTheDocument()
    expect(screen.getByText('21/01 – 20/02/2099')).toBeInTheDocument()
    expect(screen.getByText(/2 unidades × R\$\s100,00/)).toBeInTheDocument()
    expect(screen.getByText(/R\$\s200,00/)).toBeInTheDocument()
  })

  it('em teste sem prazo e sem preço: explica que não há o que pagar', async () => {
    await render({ billing: { unit_price: null } })
    expect(await screen.findByText('Teste sem data para acabar')).toBeInTheDocument()
    expect(screen.getByText('Ainda não definido')).toBeInTheDocument()
    expect(screen.getByText(/O preço ainda não foi definido/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Pagar/ })).not.toBeInTheDocument()
  })

  it('suspensa: avisa que só consulta e continua dando para pagar', async () => {
    await render({ dates: { paid_through: addDays(today(), -30), billing_day: 1 } })
    expect(await screen.findByText(/o restaurante só pode consultar/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Pagar o próximo período' })).toBeEnabled()
  })

  it('erro ao carregar: diz e deixa tentar de novo', async () => {
    installMock()
    await loginAs('owner')
    const spy = spyOnTransport()
    spy.intercept((r) => (r.url.endsWith('/subscription') ? { status: 500, body: null } : undefined))
    renderDom(
      <Providers>
        <SubscriptionPage />
      </Providers>,
    )
    const retry = await screen.findByRole('button', { name: 'Tentar novamente' })
    spy.clearIntercept()
    await userEvent.click(retry)
    expect(await screen.findByText('Em dia')).toBeInTheDocument()
  })

  it.each(['manager', 'hr', 'employee', 'admin'] as const)('nega o acesso ao papel %s', async (as) => {
    await render(undefined, as)
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})

describe('pagar', () => {
  it('leva à página do provedor em outra aba, sem pedir dado de cartão', async () => {
    const { spy } = await askCharge(opened())
    const link = await screen.findByRole('link', { name: 'Abrir a página de pagamento' })
    expect(link).toHaveAttribute('href', 'https://pagar.exemplo/abc')
    expect(link).toHaveAttribute('target', '_blank')
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')
    expect(spy.to('/subscription/charges')[0]?.body).toEqual({
      method: 'pix',
      payer: { name: 'Cantina Ltda', tax_id: '12345678000195', email: 'dono@bellavista.dev' },
    })
  })

  it('o formulário não tem campo de cartão, e aponta o documento incompleto sem chamar o servidor', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Pagar o próximo período' }))
    const dialog = await screen.findByRole('dialog', { name: 'Pagar a assinatura' })
    await user.click(within(dialog).getByRole('radio', { name: 'Cartão de crédito' }))
    expect(within(dialog).getAllByRole('textbox').map((el) => el.id)).toEqual(['payer-name', 'payer-tax-id', 'payer-email'])
    const spy = spyOnTransport()
    await user.type(within(dialog).getByLabelText(/CPF ou CNPJ/), '123')
    await user.click(within(dialog).getByRole('button', { name: 'Continuar para o pagamento' }))
    expect(await within(dialog).findByText('Digite um CPF ou CNPJ completo.')).toBeInTheDocument()
    expect(within(dialog).getByText('Digite o nome ou a razão social.')).toBeInTheDocument()
    expect(spy.to('/subscription/charges')).toHaveLength(0)
  })

  it.each([
    ['online_payment_not_configured', 409, /ainda não está ligado neste servidor/],
    ['monthly_amount_not_defined', 409, /ainda não tem valor a cobrar/],
    ['payment_provider_unavailable', 503, /não será cobrado duas vezes/],
    ['charge_refused', 422, /Motivo do servidor/],
  ])('%s: explica no formulário, que continua preenchido', async (code, status, text) => {
    await askCharge(problem(status, code))
    expect(await screen.findByText(text)).toHaveAttribute('role', 'alert')
    expect(screen.getByLabelText(/Nome ou razão social/)).toHaveValue('Cantina Ltda')
  })

  it('"Já paguei, conferir" repete o mesmo pedido: ainda aberta, avisa; paga, a assinatura muda', async () => {
    const { user, spy } = await askCharge(opened(), opened(), opened({ status: 'paid', payment_page_url: null }))
    const check = await screen.findByRole('button', { name: 'Já paguei, conferir' })
    await user.click(check)
    expect(await screen.findByText('O provedor ainda não confirmou o pagamento')).toBeInTheDocument()
    setServerSubscription({ paid_through: '2099-02-20', billing_day: 21 })
    await user.click(await screen.findByRole('button', { name: 'Já paguei, conferir' }))
    expect(await screen.findByRole('dialog', { name: 'Pagamento confirmado' })).toBeInTheDocument()
    const bodies = spy.to('/subscription/charges').map((r) => r.body)
    expect(bodies).toHaveLength(3)
    expect(new Set(bodies.map((b) => JSON.stringify(b))).size).toBe(1)
    await waitFor(() => expect(screen.getByText('Paga até 20/02/2099')).toBeInTheDocument())
  })

  it('endereço que não é https não vira link', async () => {
    await askCharge(opened({ payment_page_url: 'javascript:alert(1)' }))
    expect(await screen.findByText(/endereço de pagamento inesperado/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Abrir a página de pagamento' })).not.toBeInTheDocument()
  })
})
