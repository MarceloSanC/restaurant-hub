import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { TillOrder } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { toast } from '@/shared/ui/misc'
import { getDb, spyOnTransport } from '@/test/helpers'
import { IDS, renderPage } from '@/test/render'
import { KitchenPage, KitchenScreenPage } from './KitchenPage'
import { TablesPage } from './TablesPage'
import { TillOrdersPage } from './TillOrdersPage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

/** Na semente: 1 itens de fora, 2 recusado, 3 esperando, 4 cancelado, 5 sem certeza, 6 parado por alguém, 7 atrasado. */
const id = (n: number) => `15000000-0000-4000-8000-${String(n).padStart(12, '0')}`
const till = `/units/${IDS.centro}/till-orders`
const orders = () => apiFetch<TillOrder[]>(till)
const actOn = (n: number, action: string, body: object) => apiFetch(`${till}/${id(n)}/${action}`, { method: 'POST', body })
const only = (...keep: number[]) => {
  const db = getDb()
  db.tillSubmissions = db.tillSubmissions.filter((s) => keep.map(id).includes(s.order_id))
}
const render = (before?: () => void) =>
  renderPage(<TillOrdersPage />, { route: `/u/${IDS.centro}/mesas/caixa`, path: '/u/:unitId/mesas/caixa', as: 'employee', before })
const card = (name: RegExp) => screen.findByRole('listitem', { name })
const button = (scope: HTMLElement, name: RegExp) => within(scope).getByRole('button', { name })

afterEach(() => {
  setTransport(fetchTransport)
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('TillOrdersPage', () => {
  it('separa o que pede alguém do que ainda está no envio, com o motivo de cada um', async () => {
    await render()
    const todo = await screen.findByRole('region', { name: 'Para fazer no caixa' })
    expect(todo).toHaveTextContent('Para fazer no caixa (5)')
    expect(todo).toHaveTextContent('O caixa recebeu o pedido e recusou.')
    expect(todo).toHaveTextContent('a resposta do caixa se perdeu')
    expect(todo).toHaveTextContent('Pergunte quem ficou com ele antes de digitar.')
    const waiting = screen.getByRole('region', { name: 'Ainda no envio' })
    expect(waiting).toHaveTextContent(/O caixa não respondeu\. Nova tentativa às \d\d:\d\d/)
    expect(waiting).toHaveTextContent('o envio automático pode estar parado')
  })

  it('itens que ficaram de fora: só eles para digitar, com o total deles, e o resto avisado', async () => {
    await render(() => only(1))
    const mesa = await card(/^Mesa 2/)
    expect(within(within(mesa).getByRole('list', { name: 'Itens' })).getAllByRole('listitem')).toHaveLength(1)
    expect(mesa).toHaveTextContent(/2×Suco de laranjaSem código do caixa, R\$\s12,00 cadaR\$\s24,00TotalR\$\s24,00/)
    expect(mesa).toHaveTextContent('Já no caixa, não digite: 1× Refrigerante lata.')
  })

  it('segurar, digitar, marcar: antes de parar o envio não há código para digitar', async () => {
    const user = userEvent.setup()
    await render(() => only(3))
    const before = await card(/^Mesa 5/)
    expect(before).toHaveTextContent('Não digite ainda')
    expect(before).not.toHaveTextContent('Código')
    expect(within(before).queryByRole('button', { name: /Marcar/ })).toBeNull()

    await user.click(button(before, /^Parar o envio para digitar/))
    expect(await screen.findByText('Você parou o envio: este pedido não vai mais sozinho.')).toBeInTheDocument()
    const held = await card(/^Mesa 5/)
    expect(held).toHaveFocus()
    expect(held).toHaveTextContent('Código 301')

    await user.click(button(held, /^Marcar como digitado/))
    const dialog = await screen.findByRole('alertdialog', { name: 'O pedido já está digitado no caixa?' })
    await user.click(within(dialog).getByRole('button', { name: 'Marcar como digitado' }))
    expect(await screen.findByText('Nada para fazer no caixa')).toBeInTheDocument()
    expect(await orders()).toEqual([])
  })

  it('o envio andou antes de parar: manda não digitar e mostra como ele está', async () => {
    const warned = vi.spyOn(toast, 'warning')
    await render(() => only(3))
    const mesa = await card(/^Mesa 5/)
    Object.assign(getDb().tillSubmissions[0]!, { state: 'uncertain', problem: 'answer_lost', due_at: null, version: 11 })
    await userEvent.click(button(mesa, /^Parar o envio/))
    expect(await screen.findByText('Conferir no caixa')).toBeInTheDocument()
    expect(warned).toHaveBeenCalledWith(expect.stringMatching(/^Mesa 5, pedido das .*: não digite\./), expect.anything())
  })

  it('sem resposta ao parar o envio: não manda digitar', async () => {
    const failed = vi.spyOn(toast, 'error')
    await render(() => only(3))
    const mesa = await card(/^Mesa 5/)
    spyOnTransport().intercept((r) => {
      if (r.url.endsWith('/hold')) throw new Error('sem rede')
      return undefined
    })
    await userEvent.click(button(mesa, /^Parar o envio/))
    await waitFor(() => expect(failed).toHaveBeenCalledWith(expect.stringContaining('Não digite enquanto a lista não pedir'), expect.anything()))
    expect(screen.getByText(/Não digite ainda/)).toBeInTheDocument()
  })

  it('duas pessoas: quem marca depois é avisado, e a lista fica certa', async () => {
    const user = userEvent.setup()
    const warned = vi.spyOn(toast, 'warning')
    await render(() => only(2))
    await user.click(button(await card(/^Mesa 2/), /^Marcar como digitado/))
    const dialog = await screen.findByRole('alertdialog')
    await actOn(2, 'settle', { task: 'type_order', expected_version: 3 })
    await user.click(within(dialog).getByRole('button', { name: 'Marcar como digitado' }))
    expect(await screen.findByText('Nada para fazer no caixa')).toBeInTheDocument()
    expect(screen.queryByRole('alertdialog')).toBeNull()
    expect(warned).toHaveBeenCalledWith(expect.stringContaining('veja no caixa se não entrou duas vezes'), expect.anything())
  })

  it('sem resposta ao marcar: o diálogo fica aberto e manda conferir a lista', async () => {
    const user = userEvent.setup()
    await render(() => only(4))
    await user.click(button(await card(/^Mesa 5/), /^Marcar como cancelado no caixa/))
    spyOnTransport().intercept((r) => {
      if (r.url.endsWith('/settle')) throw new Error('sem rede')
      return undefined
    })
    const dialog = await screen.findByRole('alertdialog', { name: 'O pedido já está cancelado no caixa?' })
    await user.click(within(dialog).getByRole('button', { name: 'Marcar como cancelado no caixa' }))
    expect(await within(dialog).findByText(/Não deu para confirmar se ficou gravado/)).toBeInTheDocument()
  })

  it('sem certeza: estando no caixa, ainda falta o item que não foi', async () => {
    const user = userEvent.setup()
    await render(() => only(5))
    const mesa = await card(/^Varanda 1/)
    expect(mesa).toHaveTextContent('Não foi neste envio')
    await user.click(button(mesa, /^Marcar que está no caixa/))
    const dialog = await screen.findByRole('alertdialog', { name: 'Você viu este pedido no caixa?' })
    expect(dialog).toHaveTextContent('Ele continua na lista até você digitar')
    await user.click(within(dialog).getByRole('button', { name: 'Marcar que está no caixa' }))
    expect(await screen.findByText('Digitar o que faltou')).toBeInTheDocument()
  })

  it('enviar de novo só depois de olhar o caixa', async () => {
    const user = userEvent.setup()
    await render(() => only(5))
    await user.click(button(await card(/^Varanda 1/), /^Enviar de novo/))
    const dialog = await screen.findByRole('alertdialog', { name: 'Este pedido não está mesmo no caixa?' })
    expect(dialog).toHaveTextContent('Olhe o caixa antes.')
    await user.click(within(dialog).getByRole('button', { name: 'Enviar de novo' }))
    expect(await screen.findByText('Nada para fazer no caixa')).toBeInTheDocument()
    expect(getDb().tillSubmissions[0]).toMatchObject({ state: 'pending', version: 4 })
  })

  it('a tentativa que não terminou não oferece ação nenhuma', async () => {
    await render(() => {
      only(3)
      Object.assign(getDb().tillSubmissions[0]!, { state: 'sending', due_at: new Date(Date.now() - 600_000).toISOString() })
    })
    const mesa = await card(/^Mesa 5/)
    expect(mesa).toHaveTextContent('O pedido pode já estar no caixa.Não digite ainda.')
    expect(within(mesa).queryByRole('button')).toBeNull()
  })

  it('vazia com o envio ligado: nada a fazer, e ninguém é mandado digitar', async () => {
    await render(() => only())
    expect(await screen.findByText('Nada para fazer no caixa')).toBeInTheDocument()
    expect(screen.queryByText(/digite/)).toBeNull()
  })

  it('vazia sem envio: manda digitar cada pedido', async () => {
    await render(() => {
      only()
      getDb().shopLinks = []
    })
    expect(await screen.findByText('Os pedidos não vão sozinhos para o caixa')).toBeInTheDocument()
    expect(screen.getByText(/digite no caixa cada pedido/)).toBeInTheDocument()
  })

  it('vazia sem saber se envia: diz só o que vale nos dois casos', async () => {
    await render(() => {
      only()
      spyOnTransport().intercept((r) => {
        if (r.url.endsWith('/till-sending')) throw new Error('sem rede')
        return undefined
      })
    })
    expect(await screen.findByText('Nenhum pedido nesta lista')).toBeInTheDocument()
    expect(screen.getByText(/digite lá cada pedido/)).toBeInTheDocument()
  })

  it('sem permissão na unidade: acesso negado', async () => {
    await renderPage(<TillOrdersPage />, { route: `/u/${IDS.shopping}/mesas/caixa`, path: '/u/:unitId/mesas/caixa', as: 'employee' })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})

describe('aviso nas mesas e na cozinha', () => {
  const tables = (before?: () => void) =>
    renderPage(<TablesPage />, { route: `/u/${IDS.centro}/mesas`, path: '/u/:unitId/mesas', as: 'employee', before })

  it('conta só o que pede alguém e leva à lista', async () => {
    await tables()
    expect(await screen.findByText('6 pedidos precisam de alguém no caixa')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ver o que fazer' })).toHaveAttribute('href', `/u/${IDS.centro}/mesas/caixa`)
  })

  it('o que só espera a próxima tentativa não avisa, e a lista segue ao alcance', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    await tables(() => only(3))
    await screen.findByRole('list', { name: 'Mesas' })
    expect(screen.queryByText(/no caixa$/)).toBeNull()
    expect(screen.getByRole('link', { name: 'Pedidos para o caixa' })).toBeInTheDocument()
    Object.assign(getDb().tillSubmissions[0]!, { state: 'failed', due_at: null })
    await act(() => vi.advanceTimersByTimeAsync(30_100))
    expect(await screen.findByText('1 pedido precisa de alguém no caixa')).toBeInTheDocument()
  })

  it('na cozinha também; na tela fixa, sem link', async () => {
    const { unmount } = await renderPage(<KitchenPage />, { route: `/u/${IDS.centro}/cozinha`, path: '/u/:unitId/cozinha', as: 'employee' })
    expect(await screen.findByRole('link', { name: 'Ver o que fazer' })).toBeInTheDocument()
    unmount()
    await renderPage(<KitchenScreenPage />, { route: `/u/${IDS.centro}/cozinha/tela-cheia`, path: '/u/:unitId/cozinha/tela-cheia', as: 'employee' })
    expect(await screen.findByText(/6 pedidos precisam de alguém/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Ver o que fazer' })).toBeNull()
  })
})
