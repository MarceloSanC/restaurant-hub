import { focusManager, onlineManager } from '@tanstack/react-query'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { TransportRequest } from '@/shared/api/transport'
import { getDb, spyOnTransport, type TransportSpy } from '@/test/helpers'
import { installMock } from '@/test/render'
import CourierApp from './CourierApp'

const TOKEN = 'demo-entregas'
const KEY = 'rh:courier-link'

let server: TransportSpy
let user: ReturnType<typeof userEvent.setup>

beforeEach(() => {
  installMock()
  server = spyOnTransport()
  user = userEvent.setup()
})
afterEach(() => {
  window.sessionStorage.clear()
  window.history.replaceState(null, '', '/')
  focusManager.setFocused(undefined)
  onlineManager.setOnline(true)
  vi.restoreAllMocks()
})

function open(hash = `#${TOKEN}`) {
  window.history.replaceState(null, '', `/entrega${hash}`)
  return render(<CourierApp />)
}
const run = (token = TOKEN) => getDb().courierRuns.find((r) => r.token === token)!
const puts = () => server.requests.filter((r) => r.method === 'PUT')
const saved = () => JSON.parse(window.sessionStorage.getItem(KEY) ?? 'null') as { token: string; marks: object } | null
const stop = (name: string) => screen.findByRole('listitem', { name: new RegExp(name) })
const noSignal = (only: (r: TransportRequest) => boolean = () => true) =>
  server.intercept((request) => (only(request) ? Promise.reject(new TypeError('Failed to fetch')) : undefined))
const refuse = (status: number, code?: string) =>
  server.intercept((request) => (request.method === 'PUT' ? { status, body: { detail: 'recusa', type: 'delivery_error', code } } : undefined))

async function deliver(name: string) {
  await user.click(within(await stop(name)).getByRole('button', { name: 'Entregue' }))
  await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Marcar como entregue' }))
}
const expectNoCustomer = () => expect(document.body.textContent).not.toMatch(/Exemplo|Acácias|Modelo|Travessa/)

describe('o link', () => {
  it('sai do endereço ao abrir e vai só no cabeçalho', async () => {
    window.localStorage.setItem('rh:session', '{"accessToken":"da-equipe"}')
    open()
    await stop('Marina')
    expect(window.location.href).not.toContain(TOKEN)
    expect(window.location.pathname).toBe('/entrega')
    for (const { url, headers } of server.requests) {
      expect(url).not.toContain(TOKEN)
      expect(headers['Courier-Token']).toBe(TOKEN)
      expect(headers.Authorization).toBeUndefined()
    }
  })

  it('recarregar a aba continua abrindo a saída, sem guardar dado do cliente', async () => {
    const { unmount } = open()
    await stop('Marina')
    unmount()
    render(<CourierApp />)
    await stop('Marina')
    expect(JSON.stringify({ ...window.sessionStorage, ...window.localStorage })).not.toContain('Exemplo')
  })

  it.each([
    ['inventado', '#inventado'],
    ['com caractere que nenhum código tem', '#%C3%A9'],
    ['ausente', ''],
  ])('%s: a mesma mensagem, com o que fazer', async (_, hash) => {
    open(hash)
    expect(await screen.findByRole('heading', { name: 'Este link não abre nenhuma entrega' })).toHaveFocus()
    expect(screen.getByText(/peça um link novo ao restaurante/)).toBeInTheDocument()
    expect(server.requests.map((r) => r.headers['Courier-Token'])).toEqual(hash === '#inventado' ? ['inventado'] : [])
  })

  it('vencido com a página aberta: os clientes saem da tela', async () => {
    open()
    await stop('Marina')
    run().status = 'cancelled'
    await user.click(screen.getByRole('button', { name: 'Atualizar' }))
    await screen.findByRole('heading', { name: 'Este link não abre nenhuma entrega' })
    expectNoCustomer()
  })

  it('outro link aberto na mesma aba troca a saída', async () => {
    open()
    await stop('Marina')
    window.location.hash = '#demo-em-montagem'
    await stop('Caio')
    expect(screen.queryByText(/Marina/)).toBeNull()
    expect(window.location.hash).toBe('')
  })

  it('sem armazenamento no navegador, a página abre do mesmo jeito', async () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('bloqueado')
    })
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('bloqueado')
    })
    vi.spyOn(Storage.prototype, 'removeItem').mockImplementation(() => {
      throw new Error('bloqueado')
    })
    open()
    await stop('Marina')
    window.location.hash = '#inventado'
    await screen.findByRole('heading', { name: 'Este link não abre nenhuma entrega' })
  })
})

describe('as paradas', () => {
  it('em ordem, com endereço, observação, valor, mapa e telefone', async () => {
    open()
    const first = await stop('1. Marina')
    expect(within(first).getByText(/Rua das Acácias/)).toBeInTheDocument()
    expect(within(first).getByText(/Troco para/)).toBeInTheDocument()
    expect(within(first).getByText(/89,90/)).toBeInTheDocument()
    expect(within(first).getByRole('link', { name: 'Ligar para Marina Exemplo' })).toHaveAttribute('href', 'tel:11900000001')
    const map = within(first).getByRole('link', { name: 'Abrir no mapa' })
    expect(map).toHaveAttribute('href', expect.stringContaining('google.com/maps'))
    expect(map).toHaveAttribute('rel', 'noopener noreferrer')
    expect(within(await stop('2. Paulo')).getByText('Já está pago. Não cobre nada.')).toBeInTheDocument()
    expect(within(await stop('3. Rita')).queryByRole('link', { name: /Ligar/ })).toBeNull()
  })

  it('dado do cliente já apagado', async () => {
    Object.assign(run().stops[0]!, { customer: null, note: null, map_url: null })
    Object.assign(run().stops[1]!, { customer: null, note: null, map_url: null, outcome: 'delivered' })
    open()
    const first = await stop('1. Dados do cliente apagados')
    expect(within(first).queryByRole('link')).toBeNull()
    expect(screen.getByText('2. Dados do cliente apagados')).toBeInTheDocument()
  })

  it('saída em montagem: só mostra', async () => {
    open('#demo-em-montagem')
    await stop('Caio')
    expect(screen.getByText('A saída ainda não foi liberada')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Entregue' })).toBeNull()
  })

  it('sem sinal para abrir: diz e tenta de novo', async () => {
    server.intercept(() => ({ status: 429, body: { code: 'too_many_requests' } }))
    open()
    expect(await screen.findByText(/Espere um minuto/)).toBeInTheDocument()
    server.clearIntercept()
    await user.click(screen.getByRole('button', { name: 'Tentar de novo' }))
    await stop('Marina')
  })

  it('a atualização que falha deixa a lista e avisa', async () => {
    open()
    await stop('Marina')
    server.intercept(() => ({ status: 429, body: {} }))
    await user.click(screen.getByRole('button', { name: 'Atualizar' }))
    expect(await screen.findByText('Esta lista pode estar desatualizada')).toBeInTheDocument()
    expect(await stop('Marina')).toBeInTheDocument()
  })
})

describe('marcar', () => {
  it('entregue, com o valor a receber na confirmação', async () => {
    open()
    await user.click(within(await stop('Marina')).getByRole('button', { name: 'Entregue' }))
    const sheet = await screen.findByRole('dialog', { name: 'Marcar como entregue?' })
    expect(within(sheet).getByText(/89,90/)).toBeInTheDocument()
    await user.click(within(sheet).getByRole('button', { name: 'Marcar como entregue' }))
    expect(await screen.findByText('1 de 3 paradas marcadas')).toBeInTheDocument()
    expect(run().stops[0]).toMatchObject({ outcome: 'delivered' })
    expect(within(screen.getByRole('region', { name: 'Já marcadas' })).getByText('Entregue')).toBeInTheDocument()
  })

  it('não entregue exige o motivo; voltar não marca', async () => {
    open()
    await user.click(within(await stop('Marina')).getByRole('button', { name: 'Não entregue' }))
    await user.click(screen.getByRole('button', { name: 'Voltar' }))
    expect(puts()).toHaveLength(0)
    await user.click(within(await stop('Marina')).getByRole('button', { name: 'Não entregue' }))
    await user.click(screen.getByRole('button', { name: 'Marcar como não entregue' }))
    expect(screen.getByText('Escolha o motivo.')).toBeInTheDocument()
    await user.click(screen.getByRole('radio', { name: 'Cliente ausente' }))
    await user.click(screen.getByRole('button', { name: 'Marcar como não entregue' }))
    expect(await screen.findByText('Não entregue: cliente ausente')).toBeInTheDocument()
    expect(run().stops[0]).toMatchObject({ outcome: 'not_delivered', not_delivered_reason: 'customer_absent' })
  })

  it('a última encerra a saída e tira tudo da tela', async () => {
    run().stops.slice(1).forEach((s) => Object.assign(s, { outcome: 'delivered' }))
    open()
    await deliver('Marina')
    await screen.findByRole('heading', { name: 'Saída encerrada' })
    expectNoCustomer()
    expect(saved()).toBeNull()
  })
})

describe('sem sinal ao marcar', () => {
  it('diz que não foi enviado, sobrevive a recarregar e vai sozinho quando o sinal volta', async () => {
    const { unmount } = open()
    await stop('Marina')
    noSignal((r) => r.method === 'PUT')
    await deliver('Marina')
    expect(await screen.findByText('1 parada marcada ainda não foi enviada')).toBeInTheDocument()
    expect(screen.getByText(/Sem sinal/)).toBeInTheDocument()
    expect(within(await stop('Marina')).getByText('Entregue. Ainda não enviado.')).toBeInTheDocument()
    expect(within(await stop('Marina')).queryByRole('button', { name: 'Entregue' })).toBeNull()
    expect(run().stops[0]!.outcome).toBeNull()

    unmount()
    server.clearIntercept()
    render(<CourierApp />)
    expect(await screen.findByText('1 de 3 paradas marcadas')).toBeInTheDocument()
    expect(run().stops[0]!.outcome).toBe('delivered')
    expect(saved()?.marks).toEqual({})
  })

  it('a rede do celular voltando dispara o envio', async () => {
    open()
    await stop('Marina')
    noSignal()
    await deliver('Marina')
    await screen.findByText('1 parada marcada ainda não foi enviada')
    server.clearIntercept()
    act(() => {
      onlineManager.setOnline(false)
      onlineManager.setOnline(true)
    })
    expect(await screen.findByText('1 de 3 paradas marcadas')).toBeInTheDocument()
  })

  it('a resposta que se perdeu: reenviar repete o mesmo desfecho e não duplica', async () => {
    open()
    await stop('Marina')
    // O servidor grava, e a resposta não chega.
    server.intercept((request) => {
      if (request.method !== 'PUT') return undefined
      Object.assign(run().stops[0]!, { outcome: 'delivered' })
      return Promise.reject(new TypeError('Failed to fetch'))
    })
    await deliver('Marina')
    await screen.findByText('1 parada marcada ainda não foi enviada')
    server.clearIntercept()
    await user.click(screen.getByRole('button', { name: 'Enviar agora' }))
    expect(await screen.findByText('1 de 3 paradas marcadas')).toBeInTheDocument()
    const [first, again] = puts()
    expect(again).toMatchObject({ url: first!.url, body: first!.body })
    expect(screen.queryByText('Confira a lista')).toBeNull()
  })

  it('a resposta perdida da última parada: a saída aparece encerrada, e não vencida', async () => {
    run().stops.slice(1).forEach((s) => Object.assign(s, { outcome: 'delivered' }))
    open()
    await stop('Marina')
    server.intercept((request) => {
      if (request.method !== 'PUT') return undefined
      Object.assign(run().stops[0]!, { outcome: 'delivered' })
      run().status = 'finished'
      return Promise.reject(new TypeError('Failed to fetch'))
    })
    await deliver('Marina')
    await screen.findByText('1 parada marcada ainda não foi enviada')
    server.clearIntercept()
    await user.click(screen.getByRole('button', { name: 'Atualizar' }))
    await screen.findByRole('heading', { name: 'Saída encerrada' })
    expect(screen.queryByText(/não recebeu/)).toBeNull()
  })

  it('o link trocado com marcação por enviar: diz quantas o restaurante não recebeu', async () => {
    open()
    await stop('Marina')
    noSignal((r) => r.method === 'PUT')
    await deliver('Marina')
    await screen.findByText('1 parada marcada ainda não foi enviada')
    run().token = 'outro'
    server.clearIntercept()
    await user.click(screen.getByRole('button', { name: 'Enviar agora' }))
    expect(await screen.findByText('O restaurante não recebeu 1 parada que você marcou')).toBeInTheDocument()
    expectNoCustomer()
    // O link novo, aberto na mesma aba, leva a marcação.
    window.location.hash = '#outro'
    expect(await screen.findByText('1 de 3 paradas marcadas')).toBeInTheDocument()
    expect(run('outro').stops[0]!.outcome).toBe('delivered')
  })
})

describe('recusas', () => {
  it('a equipe marcou diferente antes: vale o que está gravado, e o entregador é avisado', async () => {
    open()
    await stop('Marina')
    Object.assign(run().stops[0]!, { outcome: 'not_delivered', not_delivered_reason: 'cancelled' })
    await deliver('Marina')
    expect(await screen.findByText(/Parada 1: o restaurante já tinha marcado diferente/)).toBeInTheDocument()
    expect(await screen.findByText('Não entregue: pedido cancelado')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Entendi' }))
    expect(screen.queryByText('Confira a lista')).toBeNull()
  })

  it.each([
    [404, 'delivery_not_in_run', /não faz mais parte desta saída/],
    [409, 'invalid_run_status', /ainda não foi liberada/],
    [422, undefined, /não aceitou/],
  ])('%s %s sai da fila com o motivo', async (status, code, message) => {
    open()
    await stop('Marina')
    refuse(status, code)
    await deliver('Marina')
    expect(await screen.findByText(message)).toBeInTheDocument()
    expect(saved()?.marks).toEqual({})
  })

  it('a entrega mudou no meio do envio: tenta de novo sem perguntar', async () => {
    open()
    await stop('Marina')
    let refusals = 0
    server.intercept((request) =>
      request.method === 'PUT' && refusals++ === 0
        ? { status: 409, body: { detail: 'mudou', type: 'delivery_error', code: 'delivery_version_conflict' } }
        : undefined,
    )
    await deliver('Marina')
    expect(await screen.findByText('1 de 3 paradas marcadas')).toBeInTheDocument()
    expect(puts()).toHaveLength(2)
  })

  it('erro do servidor em uma não segura a outra', async () => {
    open()
    await stop('Marina')
    refuse(500)
    await deliver('Marina')
    await screen.findByText('1 parada marcada ainda não foi enviada')
    const [failing] = puts()
    server.intercept((request) => (request.url === failing!.url ? { status: 500, body: 'erro' } : undefined))
    await deliver('Paulo')
    expect(await screen.findByText('1 de 3 paradas marcadas')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByText('1 parada marcada ainda não foi enviada')).toBeInTheDocument())
    expect(run().stops.map((s) => s.outcome)).toEqual([null, 'delivered', null])
  })
})
