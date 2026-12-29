import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { TableCodesPage } from './TableCodesPage'

const TABLE = (n: number) => `13000000-0000-4000-8000-${String(n).padStart(12, '0')}`
const render = (query = '', as: TestAccount = 'manager') =>
  renderPage(<TableCodesPage />, { route: `/u/${IDS.centro}/mesas/qr-codes${query}`, path: '/u/:unitId/mesas/qr-codes', as })
const sheet = () => screen.findByRole('list', { name: 'Folha de impressão' })

afterEach(() => {
  setTransport(fetchTransport)
  vi.restoreAllMocks()
})

describe('TableCodesPage', () => {
  it('uma etiqueta por mesa ativa, com nome, QR code e o endereço por extenso', async () => {
    await render()
    const labels = within(await sheet()).getAllByRole('listitem')
    expect(labels).toHaveLength(12)
    const first = labels[0] as HTMLElement
    expect(within(first).getByRole('heading', { name: 'Mesa 1' })).toBeInTheDocument()
    expect(within(first).getByRole('img', { name: 'QR code: Mesa 1' })).toBeInTheDocument()
    expect(within(first).getByText(`${window.location.origin}/mesa#demo-mesa-000000000001`)).toBeInTheDocument()
    expect(screen.queryByText('Salão dos fundos')).toBeNull()
    // jsdom roda em localhost: o aviso de endereço local tem de aparecer.
    expect(screen.getByText('Este endereço só abre neste computador')).toBeInTheDocument()
  })

  it('`?mesa=` imprime uma só, e o botão chama a impressão', async () => {
    const print = vi.spyOn(window, 'print').mockImplementation(() => {})
    await render(`?mesa=${TABLE(11)}`)
    expect(within(await sheet()).getAllByRole('listitem')).toHaveLength(1)
    expect(screen.getByRole('heading', { level: 1, name: 'QR code: Varanda 1' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Todas as mesas' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Imprimir' }))
    expect(print).toHaveBeenCalledOnce()
  })

  it('mesa desativada não tem QR code para imprimir', async () => {
    await render(`?mesa=${TABLE(13)}`)
    expect(await screen.findByText('Nenhuma mesa para imprimir')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Imprimir' })).toBeNull()
  })

  it('quem só atende não imprime', async () => {
    await render('', 'employee')
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})
