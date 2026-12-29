import { onlineManager } from '@tanstack/react-query'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { TableOrder, TableOverview, TableServiceDetail } from '@/shared/api/schema'
import { fetchTransport, setTransport, type TransportRequest } from '@/shared/api/transport'
import { connectStoredSessionAuth, getDb, spyOnTransport } from '@/test/helpers'
import { IDS, installMock, loginAs, setServerModules, setServerSubscription } from '@/test/render'
import TableApp from './TableApp'

/** Varanda 1: aberta, com um pedido recebido. Mesa 1: livre. */
const OPEN = 'demo-mesa-000000000011'
const FREE = 'demo-mesa-000000000001'
const SERVICE = '14000000-0000-4000-8000-000000000011'
const PRODUCT = (n: number) => `11000000-0000-4000-8000-00000000000${n}`
const [LASAGNA, NHOQUE, SODA, JUICE] = [PRODUCT(4), PRODUCT(5), PRODUCT(6), PRODUCT(7)]
const UNIT = `/units/${IDS.centro}`

const address = (code: string) => window.history.replaceState(null, '', `/mesa#${code}`)
function open(code = OPEN) {
  address(code)
  const user = userEvent.setup()
  return { user, ...render(<TableApp />) }
}
type User = ReturnType<typeof userEvent.setup>
const menu = () => screen.findByRole('region', { name: 'Cardápio' })
const cart = () => screen.getByRole('region', { name: 'Seu pedido' })
const pick = async (user: User, name: RegExp) => user.click(within(await menu()).getByRole('button', { name }))
const button = (name: string) => within(cart()).getByRole('button', { name })
const isPost = (r: TransportRequest) => r.method === 'POST' && r.url.endsWith('/table-ordering/orders')
const staffOrders = async () => (await apiFetch<TableServiceDetail>(`${UNIT}/table-services/${SERVICE}`)).orders
const setPrice = (id: string, price: number) => Object.assign(getDb().menuItems.find((i) => i.product_id === id) ?? {}, { price })
const soldOut = (id: string) => getDb().soldOut.push({ unit_id: IDS.centro, product_id: id })
/** A volta à aba relê o servidor na hora, sem esperar o intervalo. */
const reread = () => act(() => void window.dispatchEvent(new Event('visibilitychange')))
/** A equipe encerra a conta: cancela o que falta e fecha. */
async function closeTable() {
  for (const { order_id, version, status } of await staffOrders()) {
    if (status === 'received') await apiFetch(`${UNIT}/orders/${order_id}`, { method: 'PATCH', body: { status: 'cancelled', expected_version: version } })
  }
  await apiFetch(`${UNIT}/table-services/${SERVICE}/close`, { method: 'POST' })
}
const openTable = async (name: string) => {
  const table = (await apiFetch<TableOverview[]>(`${UNIT}/tables`)).find((t) => t.name === name)
  await apiFetch(`${UNIT}/tables/${table?.table_id}/services`, { method: 'POST' })
}

beforeEach(async () => {
  window.sessionStorage.clear()
  installMock()
  // A equipe, para o teste mexer na mesa. A página roda no mesmo navegador e não pode usar esta sessão.
  await loginAs('manager')
  connectStoredSessionAuth()
})
afterEach(() => {
  onlineManager.setOnline(true)
  configureAuth(null)
  setTransport(fetchTransport)
  window.history.replaceState(null, '', '/')
  vi.restoreAllMocks()
})

describe('o código da mesa', () => {
  it('vai só no cabeçalho, sem a sessão de quem estiver logado, e não fica guardado nem no título', async () => {
    const spy = spyOnTransport()
    const { user } = open()
    expect(await screen.findByRole('heading', { level: 1, name: 'Varanda 1' })).toBeInTheDocument()
    await pick(user, /Suco de laranja/)
    await user.click(button('Enviar pedido'))
    await screen.findByText('Pedido enviado à cozinha')
    expect(spy.requests.length).toBeGreaterThan(3)
    for (const { url, headers, body } of spy.requests) {
      expect(url).toMatch(/^\/api\/v1\/table-ordering\/(menu|orders)$/)
      expect(headers['Table-Code']).toBe(OPEN)
      expect(headers).not.toHaveProperty('Authorization')
      expect(JSON.stringify(body ?? null)).not.toContain(OPEN)
    }
    expect(JSON.stringify([{ ...window.sessionStorage }, { ...window.localStorage }, document.title])).not.toContain(OPEN)
  })

  it.each([
    ['ausente', ''],
    ['com texto que não é código', 'mesa%20d%C3%A9'],
  ])('%s: explica sem perguntar ao servidor', async (_, code) => {
    const spy = spyOnTransport()
    open(code)
    expect(await screen.findByRole('alert')).toHaveTextContent('Este QR code não está valendo')
    expect(spy.requests).toHaveLength(0)
  })

  it('trocado e com o módulo desligado dão a mesma tela, sem dizer qual dos dois', async () => {
    const first = open('codigo-trocado')
    const text = (await screen.findByRole('alert')).textContent
    expect(text).toMatch(/Peça a um atendente o QR code atual/)
    first.unmount()
    setServerModules({ ordering: false })
    open()
    expect((await screen.findByRole('alert')).textContent).toBe(text)
  })

  it('outro QR code lido na mesma aba troca de mesa e larga o pedido em montagem', async () => {
    const { user } = open()
    await pick(user, /Suco de laranja/)
    act(() => {
      address('demo-mesa-000000000005')
      window.dispatchEvent(new Event('hashchange'))
    })
    expect(await screen.findByRole('heading', { level: 1, name: 'Mesa 5' })).toBeInTheDocument()
    await menu()
    expect(cart()).toHaveTextContent('Toque nos produtos do cardápio')
  })
})

describe('cardápio e atendimento', () => {
  it('mesa fechada mostra o cardápio só para ler, e libera o pedido quando o atendente abre', async () => {
    open(FREE)
    expect(await screen.findByText('Para pedir, chame um atendente')).toBeInTheDocument()
    expect(within(await menu()).getByText('Calabresa fatiada e cebola')).toBeInTheDocument()
    expect(within(await menu()).queryAllByRole('button')).toHaveLength(0)
    await openTable('1')
    reread()
    await waitFor(async () => expect(within(await menu()).getByRole('button', { name: /Pizza calabresa/ })).toBeEnabled())
  })

  it('esgotado aparece marcado e não entra no pedido', async () => {
    open()
    const product = within(await menu()).getByRole('button', { name: /Nhoque ao sugo/ })
    expect(product).toHaveTextContent('Esgotado')
    expect(product).toBeDisabled()
    expect(getDb().soldOut).toContainEqual({ unit_id: IDS.centro, product_id: NHOQUE })
  })

  it('cardápio vazio manda ao atendente', async () => {
    getDb().menuItems = []
    open()
    expect(await screen.findByText('O cardápio não está disponível por aqui')).toBeInTheDocument()
  })

  it('acompanha o que a mesa pediu, inclusive pelo atendente, e anuncia o andamento', async () => {
    open()
    const orders = await screen.findByRole('region', { name: 'Pedidos da mesa' })
    expect(orders).toHaveTextContent(/2×Pizza calabresaSem cebola.*Total da mesa, sem os cancelados/)
    const status = screen.getAllByRole('status')[0] as HTMLElement
    expect(status).toHaveTextContent('1 pedido feito. Último: recebido.')
    const [order] = await staffOrders()
    await apiFetch(`${UNIT}/orders/${order?.order_id}`, { method: 'PATCH', body: { status: 'preparing', expected_version: 1 } })
    reread()
    await waitFor(() => expect(status).toHaveTextContent('Último: em preparo.'))
    await userEvent.click(screen.getByRole('button', { name: 'Acompanhar' }))
    expect(orders).toHaveFocus()
  })

  it('a conta encerra: a tela esquecida não mostra nem pede na conta do grupo seguinte', async () => {
    const { user, unmount } = open()
    await pick(user, /Suco de laranja/)
    await closeTable()
    await openTable('Varanda 1')
    reread()
    expect(await screen.findByText('A conta desta mesa foi encerrada')).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Seu pedido' })).toBeNull()
    // Nem recarregando: só quem diz que acabou de sentar entra no atendimento novo.
    unmount()
    open()
    await user.click(await screen.findByRole('button', { name: 'Ver o cardápio de novo' }))
    await menu()
    expect(cart()).toHaveTextContent('Toque nos produtos do cardápio')
    expect(screen.getByRole('region', { name: 'Pedidos da mesa' })).toHaveTextContent('Nenhum pedido ainda')
  })
})

describe('enviar o pedido', () => {
  it('leva atendimento, chave, produto, quantidade e observação; o pedido chega à equipe como feito pela mesa', async () => {
    const { user } = open()
    await pick(user, /Lasanha/)
    await user.type(within(cart()).getByRole('textbox', { name: 'Observação: Lasanha à bolonhesa' }), 'Sem queijo')
    await pick(user, /Suco de laranja/)
    await user.click(button('Mais um: Suco de laranja'))
    expect(cart()).toHaveTextContent(/Total deste pedidoR\$\s66,00/)
    // Botão, e não link: um `#` no endereço apagaria o código.
    await user.click(screen.getByRole('button', { name: 'Ver pedido' }))
    expect(cart()).toHaveFocus()
    expect(window.location.hash).toBe(`#${OPEN}`)

    const spy = spyOnTransport()
    await user.click(button('Enviar pedido'))
    expect(await screen.findByText('Pedido enviado à cozinha')).toBeInTheDocument()
    expect(spy.requests.filter(isPost).map((r) => r.body)).toEqual([
      {
        visit_id: SERVICE,
        request_id: expect.stringMatching(/^[0-9a-f-]{36}$/) as string,
        items: [
          { product_id: LASAGNA, quantity: 1, note: 'Sem queijo' },
          { product_id: JUICE, quantity: 2, note: null },
        ],
      },
    ])
    await waitFor(() => expect(screen.getByRole('region', { name: 'Pedidos da mesa' })).toHaveTextContent('Sem queijo'))
    const last = (await staffOrders()).at(-1) as TableOrder
    expect(last).toMatchObject({ author_kind: 'table', author_id: null, total: '66.00' })
    expect(last).not.toHaveProperty('request_key')
  })

  it.each<[string, () => unknown, RegExp, boolean]>([
    ['o preço', () => setPrice(SODA, 990), /O preço mudou: era R\$\s7,50, agora é R\$\s9,90/, true],
    ['o esgotado', () => soldOut(SODA), /Esgotado agora/, false],
    ['a saída do cardápio', () => (getDb().menuItems = getDb().menuItems.filter((i) => i.product_id !== SODA)), /Saiu do cardápio/, false],
  ])('%s que mudou entre abrir e enviar aparece antes, e nada é enviado', async (_, change, notice, sendable) => {
    const { user } = open()
    await pick(user, /Refrigerante lata/)
    const spy = spyOnTransport()
    change()
    await user.click(button('Enviar pedido'))
    expect(await within(cart()).findByRole('alert')).toHaveTextContent('O cardápio mudou agora há pouco, e nada foi enviado')
    expect(cart()).toHaveTextContent(notice)
    expect(spy.requests.filter(isPost)).toHaveLength(0)
    if (!sendable) {
      expect(button('Enviar pedido')).toBeDisabled()
      return
    }
    await user.click(button('Enviar pedido'))
    expect(await screen.findByText('Pedido enviado à cozinha')).toBeInTheDocument()
    expect((await staffOrders()).at(-1)?.total).toBe('9.90')
  })

  it('o preço que muda no último instante é dito na confirmação', async () => {
    const { user } = open()
    await pick(user, /Refrigerante lata/)
    const spy = spyOnTransport()
    spy.intercept((r) => {
      if (isPost(r)) setPrice(SODA, 990)
      return undefined
    })
    await user.click(button('Enviar pedido'))
    expect(await screen.findByText(/O preço mudou na hora do envio.*Ficou em R\$\s9,90/)).toBeInTheDocument()
  })

  it('esgota no último instante: o servidor recusa, e o pedido volta a poder mudar', async () => {
    const { user } = open()
    await pick(user, /Refrigerante lata/)
    const spy = spyOnTransport()
    spy.intercept((r) => {
      if (isPost(r)) soldOut(SODA)
      return undefined
    })
    await user.click(button('Enviar pedido'))
    expect(await within(cart()).findByRole('alert')).toHaveTextContent('Um dos produtos esgotou agora há pouco')
    await user.click(await within(cart()).findByRole('button', { name: 'Tirar Refrigerante lata' }))
    expect(cart()).toHaveTextContent('Toque nos produtos do cardápio')
  })

  it('restaurante sem poder receber pedidos: manda chamar o atendente, sem dizer por quê', async () => {
    setServerSubscription({ paid_through: '2020-01-01' }, { blocks_writes: true })
    const { user } = open()
    await pick(user, /Refrigerante lata/)
    await user.click(button('Enviar pedido'))
    const alert = await within(cart()).findByRole('alert')
    expect(alert).toHaveTextContent('Não é possível pedir por aqui agora. Chame um atendente.')
    expect(document.body.textContent).not.toMatch(/assinatura|pagamento/i)
    expect(button('Tirar Refrigerante lata')).toBeEnabled()
  })

  it('recusa que a tela não conhece vira frase neutra, sem o texto do servidor', async () => {
    const { user } = open()
    await pick(user, /Refrigerante lata/)
    spyOnTransport().intercept((r) => (isPost(r) ? { status: 422, body: { detail: 'pedido 123 inválido', type: 'ordering_error', code: 'x' } } : undefined))
    await user.click(button('Enviar pedido'))
    expect(await within(cart()).findByRole('alert')).toHaveTextContent(/^Não foi possível fazer o pedido. Chame um atendente.$/)
  })
})

describe('rede ruim', () => {
  const offline = () => Promise.reject(new TypeError('Failed to fetch'))

  /** O servidor grava o pedido, e a resposta se perde. */
  function loseFirstReply() {
    const spy = spyOnTransport()
    let lost = false
    spy.intercept((r) => {
      if (!isPost(r) || lost) return undefined
      lost = true
      return apiFetch('/table-ordering/orders', { method: 'POST', body: r.body, headers: { 'Table-Code': OPEN }, auth: false }).then(offline)
    })
    return spy
  }

  it('a resposta se perde: reenviar repete a mesma chave e o mesmo conteúdo, e a cozinha recebe um pedido só', async () => {
    const before = (await staffOrders()).length
    const { user } = open()
    await pick(user, /Refrigerante lata/)
    const spy = loseFirstReply()
    await user.click(button('Enviar pedido'))
    expect(await within(cart()).findByText('Não deu para confirmar se o pedido chegou')).toBeInTheDocument()
    // Mudar o pedido agora criaria outro: até a resposta chegar, ele só se repete ou se larga.
    expect(within(cart()).queryByRole('textbox')).toBeNull()
    expect(within(await menu()).queryAllByRole('button')).toHaveLength(0)

    await user.click(button('Enviar de novo'))
    expect(await screen.findByText('Pedido enviado à cozinha')).toBeInTheDocument()
    const sent = spy.requests.filter(isPost).map((r) => r.body)
    expect(sent.at(-1)).toEqual(sent[0])
    expect(await staffOrders()).toHaveLength(before + 1)
  })

  it('recarregar a página depois da queda guarda o pedido e a chave', async () => {
    const before = (await staffOrders()).length
    const { user, unmount } = open()
    await pick(user, /Refrigerante lata/)
    loseFirstReply()
    await user.click(button('Enviar pedido'))
    await within(cart()).findByText('Não deu para confirmar se o pedido chegou')
    unmount()
    open()
    await menu()
    await user.click(button('Enviar de novo'))
    expect(await screen.findByText('Pedido enviado à cozinha')).toBeInTheDocument()
    expect(await staffOrders()).toHaveLength(before + 1)
  })

  it('o produto esgota depois do envio sem resposta: ainda dá para reenviar, porque o pedido já entrou', async () => {
    const { user } = open()
    await pick(user, /Refrigerante lata/)
    loseFirstReply()
    await user.click(button('Enviar pedido'))
    await within(cart()).findByText('Não deu para confirmar se o pedido chegou')
    soldOut(SODA)
    await user.click(button('Enviar de novo'))
    await within(cart()).findByText(/O cardápio mudou agora há pouco/)
    await user.click(button('Enviar de novo'))
    expect(await screen.findByText('Pedido enviado à cozinha')).toBeInTheDocument()
  })

  it('excesso de envios no reenvio não apaga a dúvida; dá para largar e montar outro', async () => {
    const { user } = open()
    await pick(user, /Refrigerante lata/)
    const spy = spyOnTransport()
    let answer: () => Promise<never> | { status: number; body: unknown } = offline
    spy.intercept((r) => (isPost(r) ? answer() : undefined))
    await user.click(button('Enviar pedido'))
    await within(cart()).findByText('Não deu para confirmar se o pedido chegou')
    answer = () => ({ status: 429, body: { detail: 'muitas requisições', type: 'ordering_error', code: 'too_many_requests' } })
    await user.click(button('Enviar de novo'))
    expect(await within(cart()).findByText(/Espere um minuto e tente de novo/)).toBeInTheDocument()
    expect(within(cart()).getByText('Não deu para confirmar se o pedido chegou')).toBeInTheDocument()
    await user.click(button('Largar este pedido e montar outro'))
    await pick(user, /Suco de laranja/)
    expect(button('Enviar pedido')).toBeEnabled()
  })

  it('sem rede antes de enviar: diz que nada saiu, e avisa de quando é o que está na tela', async () => {
    const { user } = open()
    await pick(user, /Refrigerante lata/)
    const spy = spyOnTransport()
    spy.intercept(offline)
    await user.click(button('Enviar pedido'))
    expect(await within(cart()).findByRole('alert')).toHaveTextContent('Sem conexão: nada foi enviado')
    expect(spy.requests.filter(isPost)).toHaveLength(0)
    expect(await screen.findByText('Sem conexão com o servidor')).toBeInTheDocument()
    expect(button('Enviar pedido')).toBeEnabled()
  })

  it('aparelho sem rede nenhuma: o envio diz que nada saiu, em vez de ficar esperando a rede voltar', async () => {
    const { user } = open()
    await pick(user, /Refrigerante lata/)
    const spy = spyOnTransport()
    spy.intercept(offline)
    onlineManager.setOnline(false)
    await user.click(button('Enviar pedido'))
    expect(await within(cart()).findByRole('alert')).toHaveTextContent('Sem conexão: nada foi enviado')
    onlineManager.setOnline(true)
    expect(spy.requests.filter(isPost)).toHaveLength(0)
  })

  it.each([
    [429, /Espere um minuto/],
    [500, /Confira a internet do aparelho/],
  ])('o cardápio não abre (HTTP %s): explica, e tentar de novo resolve', async (status, message) => {
    const spy = spyOnTransport()
    spy.intercept(() => ({ status, body: null }))
    const { user } = open()
    expect(await screen.findByRole('alert')).toHaveTextContent(message)
    spy.clearIntercept()
    await user.click(screen.getByRole('button', { name: 'Tentar de novo' }))
    expect(await menu()).toBeInTheDocument()
  })
})
