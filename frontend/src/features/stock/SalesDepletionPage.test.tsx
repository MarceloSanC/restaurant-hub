import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { StockEntry } from '@/shared/api/schema'
import { getTransport, setTransport } from '@/shared/api/transport'
import { connectStoredSessionAuth } from '@/test/helpers'
import { getServerDb, IDS, renderPage, type TestAccount } from '@/test/render'
import { SalesDepletionPage } from './SalesDepletionPage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const DAY = '2026-12-16'
const id = (n: number) => `12000000-0000-4000-8000-00000000000${n}`
const entriesOf = (n: number) => apiFetch<StockEntry[]>(`/units/${IDS.centro}/stock/${id(n)}/entries`)

function LocationProbe() {
  const { pathname, search, state } = useLocation()
  return <span data-testid="location">{JSON.stringify({ to: pathname + search, state })}</span>
}
const location = () => JSON.parse(screen.getByTestId('location').textContent ?? '{}') as { to: string; state: unknown }

/** A venda do dia no servidor; a de outra pessoa entra sem a tela saber. */
function sell(products: Array<[code: string, name: string, quantity: string]>, day = DAY) {
  const db = getServerDb()
  db.salesDays = [
    ...db.salesDays.filter((s) => s.day !== day),
    {
      unit_id: IDS.centro,
      day,
      source: 'file',
      imported_by: IDS.users.manager,
      imported_at: '2026-12-17T12:00:00Z',
      products: products.map(([product_code, product_name, quantity]) => ({ product_code, product_name, quantity, amount: 1000 })),
    },
  ]
}
const PIZZA: [string, string, string] = ['101', 'Pizza margherita', '10.000']
const TWO_LEFT_OUT: Array<[string, string, string]> = [PIZZA, ['102', 'Pizza calabresa', '4.000'], ['905', 'Buffet por quilo', '5.250']]

interface Options {
  day?: string
  as?: TestAccount
  modules?: Record<string, boolean>
  before?: () => void | Promise<void>
}
async function render({ day = DAY, as = 'manager', modules, before = () => sell(TWO_LEFT_OUT) }: Options = {}) {
  await renderPage(<SalesDepletionPage />, {
    route: `/u/${IDS.centro}/estoque/baixa${day ? `?dia=${day}` : ''}`,
    path: '/u/:unitId/estoque/baixa',
    as,
    modules,
    before: async () => {
      // As contagens da semente encerrariam os insumos deste dia.
      for (const entry of getServerDb().stockEntries) if (entry.kind === 'count') entry.kind = 'receipt'
      connectStoredSessionAuth()
      await before()
    },
    extraRoutes: [{ path: '*', element: <LocationProbe /> }],
  })
  return userEvent.setup()
}
const lines = () => screen.findByRole('list', { name: /^O que (sai|saiu) do estoque/ })
const line = async (name: string) => within(await lines()).getByRole('link', { name }).closest('li') as HTMLElement
const leftOut = (reason: string) => within(screen.getByRole('list', { name: new RegExp(`^${reason}`) }))
const countOn = (n: number, counted_quantity: string) =>
  apiFetch(`/units/${IDS.centro}/stock/${id(n)}/counts`, { method: 'POST', body: { counted_quantity } })

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-17T15:00:00Z') })
})
afterEach(() => vi.useRealTimers())

describe('SalesDepletionPage: dar baixa', () => {
  it('sem dia na URL abre ontem, com a prévia do que sai e do saldo que fica', async () => {
    await render({ day: '' })
    expect(screen.getByRole('heading', { level: 2, name: 'quarta-feira, 16 de dezembro' })).toBeInTheDocument()
    expect(await line('Tomate italiano')).toHaveTextContent('-1,2 kgSaldo 22,5 kg → 21,3 kg')
    expect(await line('Muçarela')).toHaveTextContent('Negativo')
    expect(screen.getByText('Ainda não baixado')).toBeInTheDocument()
    expect(await entriesOf(1)).toHaveLength(4)
  })

  it('dá baixa uma vez, e diz quem e quando', async () => {
    const user = await render()
    await user.click(await screen.findByRole('button', { name: 'Dar baixa' }))
    expect(await screen.findByText('Baixado')).toBeInTheDocument()
    expect(screen.getByText(/Última baixa em/)).toHaveTextContent(/17\/12\/2026.*· Você$/)
    expect(await line('Tomate italiano')).toHaveTextContent('-1,2 kgSaldo agora 21,3 kg')
    expect(screen.queryByRole('button', { name: /baixa/i })).toBeNull()
    expect((await entriesOf(1))[0]).toMatchObject({ kind: 'sale', sales_day: DAY, delta: '-1.200' })
  })

  it.each([
    ['Sílvio Barros', 'Sílvio Barros'],
    [null, 'Nome não informado'],
  ])('a baixa do dono, que o gerente não vê na lista de usuários, traz o nome dele: %s', async (name, shown) => {
    await render({
      before: () => {
        sell([PIZZA])
        const db = getServerDb()
        const at = '2026-12-17T13:00:00Z'
        for (const user of db.users) if (user.id === IDS.users.owner) user.name = name
        db.salesDepletions.push({ unit_id: IDS.centro, day: DAY, first_at: at, depleted_by: IDS.users.owner, depleted_at: at })
      },
    })
    expect(await screen.findByText(/Última baixa em/)).toHaveTextContent(new RegExp(`· ${shown}$`))
  })

  it('refazer mostra o que muda e diz que substitui, não soma', async () => {
    const user = await render({
      before: async () => {
        sell([PIZZA])
        await apiFetch(`/units/${IDS.centro}/sales-depletions/${DAY}`, { method: 'PUT' })
        sell([['101', 'Pizza margherita', '20.000']])
      },
    })
    expect(await screen.findByText('Falta refazer')).toBeInTheDocument()
    expect(screen.getByText(/substitui, não soma/)).toBeInTheDocument()
    expect(await line('Tomate italiano')).toHaveTextContent('-2,4 kgEra -1,2 kg · Saldo 21,3 kg → 20,1 kg')
    await user.click(screen.getByRole('button', { name: 'Refazer baixa' }))
    expect(await screen.findByText('Baixado')).toBeInTheDocument()
    expect(await line('Tomate italiano')).toHaveTextContent('Saldo agora 20,1 kg')
  })

  it('a venda corrigida para "sem venda" devolve o que estava baixado', async () => {
    const user = await render({
      before: async () => {
        sell([PIZZA])
        await apiFetch(`/units/${IDS.centro}/sales-depletions/${DAY}`, { method: 'PUT' })
        sell([])
      },
    })
    expect(await line('Tomate italiano')).toHaveTextContent('0 kgVolta ao estoque: 1,2 kg · Saldo 21,3 kg → 22,5 kg')
    await user.click(screen.getByRole('button', { name: 'Refazer baixa' }))
    expect(await screen.findByText('Dia importado, sem nada a baixar')).toBeInTheDocument()
  })

  it('dia que ainda não acabou avisa antes de baixar, e depois diz que a baixa é parcial', async () => {
    const user = await render({ day: '2026-12-17', before: () => sell([PIZZA], '2026-12-17') })
    expect(await screen.findByText('Este dia ainda não acabou')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Dar baixa' }))
    expect(await screen.findByText('Baixa parcial: este dia ainda não acabou')).toBeInTheDocument()
  })

  it('baixou com o dia aberto, contou e refez com a venda completa: o contado fica como a contagem deixou', async () => {
    const user = await render({
      before: async () => {
        vi.setSystemTime(new Date('2026-12-16T18:00:00Z'))
        sell([PIZZA])
        await apiFetch(`/units/${IDS.centro}/sales-depletions/${DAY}`, { method: 'PUT' })
        vi.setSystemTime(new Date('2026-12-16T19:00:00Z'))
        await countOn(1, '20')
        vi.setSystemTime(new Date('2026-12-17T15:00:00Z'))
        sell([['101', 'Pizza margherita', '30.000']])
      },
    })
    await user.click(await screen.findByRole('button', { name: 'Refazer baixa' }))
    expect(await screen.findByText('Baixado')).toBeInTheDocument()
    expect(leftOut('Insumo já contado').getByRole('listitem')).toHaveTextContent('Gasto na venda: 3,6 kg · baixado: 1,2 kg · saldo agora: 20 kg')
    expect(screen.getByText(/Se a casa ainda vendia quando contou, .* conte de novo/)).toBeInTheDocument()
  })

  it('venda importada com o dia aberto: passado o dia, manda conferir se ela está inteira', async () => {
    await render({
      before: () => {
        sell([PIZZA])
        const sales = getServerDb().salesDays.find((s) => s.day === DAY)
        if (sales) sales.imported_at = '2026-12-17T01:00:00Z'
      },
    })
    expect(await screen.findByText('A venda foi importada antes de o dia acabar')).toBeInTheDocument()
  })

  it('resposta que se perde: diz que repetir é seguro, e a tela mostra o que ficou gravado', async () => {
    const user = await render()
    await lines()
    const real = getTransport()
    setTransport(async (request) => {
      const response = await real(request)
      return request.method === 'PUT' ? { status: 503, body: null } : response
    })
    await user.click(screen.getByRole('button', { name: 'Dar baixa' }))
    expect(await screen.findByText(/o mesmo dia não baixa duas vezes/)).toBeInTheDocument()
    expect(await screen.findByText('Baixado')).toBeInTheDocument()
  })

  it('gasto acima do que cabe num lançamento: explica onde conferir', async () => {
    await render({ before: () => sell([['101', 'Pizza margherita', '900000000.000']]) })
    expect(await screen.findByText(/Confira a quantidade na ficha técnica e na venda/)).toBeInTheDocument()
  })
})

describe('SalesDepletionPage: o que ficou de fora', () => {
  it('código sem produto leva ao cadastro já preenchido, e sabe voltar', async () => {
    const user = await render()
    await lines()
    expect(leftOut('Código sem produto').getByText('Cód. 905 · quantidade 5,25')).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: 'Cadastrar produto Buffet por quilo' }))
    expect(location()).toEqual({
      to: '/produtos?codigo=905&nome=Buffet+por+quilo',
      state: { returnTo: { path: `/u/${IDS.centro}/estoque/baixa?dia=${DAY}`, label: 'Baixa do dia' } },
    })
  })

  it('produto sem ficha leva à ficha dele', async () => {
    const user = await render()
    await lines()
    await user.click(leftOut('Produto sem ficha técnica').getByRole('link', { name: 'Fazer a ficha de Pizza calabresa' }))
    expect(location().to).toBe('/produtos/11000000-0000-4000-8000-000000000002/ficha')
  })

  it('insumo já contado: explica, deixa os outros seguirem e abre a contagem ali mesmo', async () => {
    const user = await render({
      before: async () => {
        sell([PIZZA])
        await countOn(1, '20')
      },
    })
    await lines()
    expect(leftOut('Insumo já contado').getByRole('listitem')).toHaveTextContent('Gasto na venda: 1,2 kg · baixado: 0 kg · saldo agora: 20 kg')
    expect(within(await lines()).queryByText('Tomate italiano')).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Contar Tomate italiano de novo' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText(/Quanto há agora/), '19')
    await user.click(within(dialog).getByRole('button', { name: 'Salvar contagem' }))
    await waitFor(() => expect(leftOut('Insumo já contado').getByRole('listitem')).toHaveTextContent('saldo agora: 19 kg'))
  })

  it('só pendências: nada a baixar ainda, e sem botão que não faria nada', async () => {
    await render({ before: () => sell([['905', 'Buffet por quilo', '1.000']]) })
    expect(await screen.findByText('Nada a baixar')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /baixa$/i })).toBeNull()
  })

  it('sem pendência, diz que está completo', async () => {
    await render({ before: () => sell([PIZZA]) })
    expect(await screen.findByText('Tudo o que foi vendido tem produto e ficha técnica.')).toBeInTheDocument()
  })
})

describe('SalesDepletionPage: dia e acesso', () => {
  it('não importado e importado sem venda são telas diferentes', async () => {
    const user = await render({
      before: () => {
        sell([])
        getServerDb().salesDays = getServerDb().salesDays.filter((s) => s.day !== '2026-12-15')
      },
    })
    expect(await screen.findByText('Dia importado, sem nada a baixar')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Dia anterior' }))
    expect(await screen.findByText('A venda deste dia não foi importada')).toBeInTheDocument()
    expect(screen.getByText(/Não quer dizer que não houve venda/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Importar arquivo' })).toHaveAttribute('href', `/u/${IDS.centro}/vendas/importar`)
  })

  it('com Vendas desligado, não oferece uma tela que não abre', async () => {
    await render({ day: '2026-12-15', modules: { pos: false }, before: () => void (getServerDb().salesDays = []) })
    expect(await screen.findByText(/O módulo Vendas, por onde ela chega, está desligado/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Importar arquivo' })).toBeNull()
  })

  it('não passa de hoje', async () => {
    const user = await render()
    await lines()
    await user.click(screen.getByRole('button', { name: 'Próximo dia' }))
    expect(screen.getByRole('button', { name: 'Próximo dia' })).toBeDisabled()
    expect(screen.getByLabelText('Dia da venda')).toHaveValue('2026-12-17')
  })

  it.each(['hr', 'employee'] as const)('%s recebe "Acesso negado"', async (as) => {
    await render({ as })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})
