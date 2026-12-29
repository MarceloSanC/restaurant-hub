import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { toast } from '@/shared/ui/misc'
import { getDb, spyOnTransport } from '@/test/helpers'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { UnitMenuPage } from './UnitMenuPage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const PRODUCT = (n: number) => `11000000-0000-4000-8000-00000000000${n}`
async function open(as: TestAccount = 'employee', before?: () => void) {
  await renderPage(<UnitMenuPage />, { route: `/u/${IDS.centro}/cardapio`, path: '/u/:unitId/cardapio', as, before })
  return userEvent.setup()
}
const soldOut = (name: string) => screen.findByRole('switch', { name: `Esgotado: ${name}` })
const inServer = (n: number) => getDb().soldOut.filter((s) => s.product_id === PRODUCT(n)).map((s) => s.unit_id)

afterEach(() => {
  setTransport(fetchTransport)
  vi.restoreAllMocks()
})

describe('UnitMenuPage', () => {
  it('o funcionário marca e desmarca o esgotado, só nesta unidade, e não vê a edição do cardápio', async () => {
    const done = vi.spyOn(toast, 'success')
    const user = await open()
    expect(await soldOut('Nhoque ao sugo')).toBeChecked()
    expect(await soldOut('Pizza calabresa')).not.toBeChecked()
    await user.click(await soldOut('Pizza calabresa'))
    await waitFor(() => expect(done).toHaveBeenCalledWith('Pizza calabresa: esgotado nesta unidade.'))
    expect(inServer(2)).toEqual([IDS.centro])
    await waitFor(async () => expect(await soldOut('Pizza calabresa')).toBeEnabled())
    await user.click(await soldOut('Pizza calabresa'))
    await waitFor(() => expect(inServer(2)).toEqual([]))
    expect(screen.queryByRole('link', { name: 'Editar o cardápio' })).toBeNull()
  })

  it('se o servidor recusa, diz qual produto ficou como estava e o botão volta', async () => {
    const failed = vi.spyOn(toast, 'error')
    const user = await open()
    await soldOut('Pizza calabresa')
    getDb().products = getDb().products.filter((p) => p.id !== PRODUCT(2))
    await user.click(await soldOut('Pizza calabresa'))
    await waitFor(() => expect(failed).toHaveBeenCalledWith(expect.stringMatching(/^Pizza calabresa ficou como estava\. Este produto não foi encontrado/)))
    expect(await soldOut('Pizza calabresa')).not.toBeChecked()
  })

  it('a volta à aba mostra o que outra pessoa marcou', async () => {
    await open()
    expect(await soldOut('Suco de laranja')).not.toBeChecked()
    getDb().soldOut.push({ unit_id: IDS.centro, product_id: PRODUCT(7) })
    act(() => void window.dispatchEvent(new Event('visibilitychange')))
    await waitFor(async () => expect(await soldOut('Suco de laranja')).toBeChecked())
  })

  it('busca por nome ou grupo, sem acento, e diz quando nada bate', async () => {
    const user = await open('manager')
    await soldOut('Pizza calabresa')
    const search = screen.getByRole('searchbox', { name: 'Buscar no cardápio' })
    await user.type(search, 'pizzas')
    expect(screen.getAllByRole('switch')).toHaveLength(3)
    await user.clear(search)
    await user.type(search, 'xyz')
    expect(screen.getByText('Nenhum produto encontrado')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Limpar busca' }))
    expect(screen.getAllByRole('switch').length).toBeGreaterThan(3)
    expect(screen.getByRole('link', { name: 'Editar o cardápio' })).toHaveAttribute('href', '/cardapio')
  })

  it.each([
    ['manager', true],
    ['employee', false],
  ] as const)('cardápio vazio: %s recebe o caminho certo', async (as, canBuild) => {
    await open(as, () => void (getDb().menuItems = []))
    const empty = (await screen.findByText('O cardápio está vazio')).parentElement as HTMLElement
    expect(within(empty).queryByRole('link', { name: 'Montar o cardápio' }) !== null).toBe(canBuild)
    expect(within(empty).queryByText(/Quem monta o cardápio é o dono ou o gerente/) !== null).toBe(!canBuild)
  })

  it('quem não opera o cardápio não o lê', async () => {
    const spy = { requests: [] as Array<{ url: string }> }
    await open('admin', () => void Object.assign(spy, spyOnTransport()))
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(spy.requests.filter((r) => r.url.includes('/menu'))).toEqual([])
  })
})
