import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { getTransport, setTransport } from '@/shared/api/transport'
import { getServerDb, IDS, renderPage, type TestAccount } from '@/test/render'
import { ReplenishmentPage } from './ReplenishmentPage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

async function render(as: TestAccount = 'manager', { scenario = 'nominal' as 'nominal' | 'empty', before = () => {} } = {}) {
  await renderPage(<ReplenishmentPage />, { route: `/u/${IDS.centro}/estoque/reposicao`, path: '/u/:unitId/estoque/reposicao', as, scenario, before })
  return userEvent.setup()
}
const group = (name: string) => screen.findByRole('list', { name: new RegExp(`^${name}`) })
const rows = async (name: string) => within(await group(name)).getAllByRole('listitem').map((row) => row.textContent)
const alertSwitch = () => screen.findByRole('switch', { name: 'Avisar por e-mail' })

describe('ReplenishmentPage: a lista', () => {
  it('mostra quanto há, o ponto e a diferença, com o que falta mais primeiro', async () => {
    await render()
    expect(await rows('Para repor')).toEqual([
      'MuçarelaHá -1,25 kg · ponto 4 kgFalta 5,25 kgMudar ponto',
      'Tomate italianoHá 22,5 kg · ponto 30 kgFalta 7,5 kgMudar ponto',
    ])
    expect(await rows('Acima do ponto')).toEqual(['Azeite de olivaHá 9,75 L · ponto 5 LMudar ponto'])
    expect(await rows('Sem ponto')).toHaveLength(5)
  })

  it('define o ponto; o insumo entra na lista, e no ponto exato já conta', async () => {
    const user = await render()
    await group('Sem ponto')
    await user.click(screen.getByRole('button', { name: 'Definir ponto de Limão' }))
    const dialog = await screen.findByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Salvar ponto' }))
    expect(within(dialog).getByText('Digite a quantidade.')).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText(/Repor quando/), '55,5')
    await user.click(within(dialog).getByRole('button', { name: 'Salvar ponto' }))
    await waitFor(async () => expect((await rows('Para repor')).at(-1)).toBe('LimãoHá 55,5 peças · ponto 55,5 peçasNo pontoMudar ponto'))
  })

  it('zero vale, e tirar o ponto devolve o insumo aos sem ponto', async () => {
    const user = await render()
    await group('Acima do ponto')
    await user.click(screen.getByRole('button', { name: 'Mudar ponto de Azeite de oliva' }))
    const field = await screen.findByLabelText(/Repor quando/)
    expect(field).toHaveValue('5')
    await user.clear(field)
    await user.type(field, '0')
    await user.click(screen.getByRole('button', { name: 'Salvar ponto' }))
    await waitFor(async () => expect(await rows('Acima do ponto')).toEqual(['Azeite de olivaHá 9,75 L · ponto 0 LMudar ponto']))
    await user.click(screen.getByRole('button', { name: 'Mudar ponto de Azeite de oliva' }))
    await user.click(await screen.findByRole('button', { name: 'Tirar ponto' }))
    await waitFor(() => expect(screen.queryByRole('list', { name: /^Acima do ponto/ })).toBeNull())
    expect(await rows('Sem ponto')).toHaveLength(6)
  })

  it('insumo apagado por outra pessoa: a recusa aparece no diálogo', async () => {
    const user = await render()
    await group('Sem ponto')
    await user.click(screen.getByRole('button', { name: 'Definir ponto de Essência de baunilha' }))
    getServerDb().ingredients = getServerDb().ingredients.filter((i) => i.name !== 'Essência de baunilha')
    await user.type(await screen.findByLabelText(/Repor quando/), '10')
    await user.click(screen.getByRole('button', { name: 'Salvar ponto' }))
    expect(await screen.findByText(/Este insumo não existe mais/)).toBeInTheDocument()
  })

  it('busca nos três grupos; sem resultado, diz', async () => {
    const user = await render()
    await group('Sem ponto')
    await user.type(screen.getByRole('searchbox', { name: 'Buscar insumo' }), 'oregano')
    expect(await rows('Sem ponto')).toEqual(['OréganoHá 1.500 gDefinir ponto'])
    expect(screen.queryByRole('list', { name: /^Para repor/ })).toBeNull()
    await user.type(screen.getByRole('searchbox', { name: 'Buscar insumo' }), 'xyz')
    expect(screen.getByText('Nenhum insumo encontrado')).toBeInTheDocument()
  })

  it('nenhum ponto, nada a repor e nenhum insumo são três estados', async () => {
    await render('manager', { before: () => void (getServerDb().reorderPoints = []) })
    expect(await screen.findByText('Nenhum ponto de reposição ainda')).toBeInTheDocument()
  })
  it('tudo acima do ponto', async () => {
    await render('manager', { before: () => void getServerDb().reorderPoints.splice(0, 2) })
    expect(await screen.findByText('Nada para repor agora')).toBeInTheDocument()
  })
  it('restaurante sem insumo aponta o Estoque', async () => {
    await render('manager', { scenario: 'empty' })
    expect(await screen.findByRole('link', { name: 'Cadastrar no Estoque' })).toHaveAttribute('href', `/u/${IDS.centro}/estoque`)
  })

  it.each(['hr', 'employee'] as const)('%s recebe "Acesso negado"', async (as) => {
    await render(as)
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})

describe('ReplenishmentPage: aviso por e-mail', () => {
  it('nasce desligado; ligar vale só para quem ligou', async () => {
    const user = await render()
    expect(await alertSwitch()).not.toBeChecked()
    await user.click(await alertSwitch())
    await waitFor(async () => expect(await alertSwitch()).toBeChecked())
    expect(getServerDb().stockAlerts).toEqual([{ unit_id: IDS.centro, user_id: IDS.users.manager }])
    await waitFor(async () => expect(await alertSwitch()).toBeEnabled())
    await user.click(await alertSwitch())
    await waitFor(() => expect(getServerDb().stockAlerts).toEqual([]))
  })

  it('se não gravar, o interruptor volta e o motivo aparece', async () => {
    const user = await render()
    await alertSwitch()
    const real = getTransport()
    setTransport((request) => (request.method === 'PUT' ? Promise.resolve({ status: 503, body: null }) : real(request)))
    await user.click(await alertSwitch())
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(await alertSwitch()).not.toBeChecked()
  })
})
