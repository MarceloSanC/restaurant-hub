import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { toast } from '@/shared/ui/misc'
import { getDb, spyOnTransport } from '@/test/helpers'
import { IDS, renderPage } from '@/test/render'
import { RunPage } from './RunPage'
import { confirm, courierId, deliveryIn, dialog, headings, press, runIn, RUN } from './testkit'

const render = (run: string, before?: () => void) =>
  renderPage(<RunPage />, { route: `/u/${IDS.centro}/entregas/saidas/${run}`, path: '/u/:unitId/entregas/saidas/:runId', as: 'manager', before })
const stops = async () => {
  await screen.findByRole('list', { name: 'Paradas' })
  return headings('Paradas')
}
const TWO = ['Parada 1: Helena Couto', 'Parada 2: Otávio Brandão']

afterEach(() => {
  setTransport(fetchTransport)
  vi.restoreAllMocks()
})

describe('RunPage — montagem', () => {
  it('mostra as paradas na ordem, o total e o mapa de cada uma', async () => {
    await render(RUN.planned)
    expect(await stops()).toEqual(TWO)
    expect(within(screen.getByRole('region', { name: 'Valor a receber' })).getByText(/94,90/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Abrir no mapa o endereço de Helena Couto' })).toHaveAttribute('href', expect.stringContaining('google.com/maps'))
  })

  it('reordena só com o teclado: o foco acompanha a entrega e a posição é anunciada', async () => {
    await render(RUN.planned)
    await stops()
    const user = userEvent.setup()
    act(() => screen.getByRole('button', { name: 'Descer Helena Couto' }).focus())
    await user.keyboard('{Enter}')
    await waitFor(() => expect(headings('Paradas')).toEqual(['Parada 1: Otávio Brandão', 'Parada 2: Helena Couto']))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Descer Helena Couto' })).toHaveFocus())
    expect(screen.getByText('Helena Couto agora é a 2ª parada de 2.')).toBeInTheDocument()
    expect(runIn(RUN.planned)).toMatchObject({ version: 2, stops: [{ delivery_id: deliveryIn(6).delivery_id }, { delivery_id: deliveryIn(5).delivery_id }] })
    // Já é a última: o botão segue com o foco e não grava nada.
    await user.keyboard('{Enter}')
    expect(runIn(RUN.planned).version).toBe(2)
  })

  it('retira e inclui; a retirada volta a poder ser incluída', async () => {
    await render(RUN.planned)
    await stops()
    const user = userEvent.setup()
    await press(user, 'Retirar Helena Couto')
    await waitFor(() => expect(headings('Paradas')).toEqual(['Parada 1: Otávio Brandão']))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Retirar Otávio Brandão' })).toHaveFocus())
    await press(user, 'Incluir entregas')
    const box = within(await dialog())
    await user.click(await box.findByRole('checkbox', { name: /Helena Couto/ }))
    await user.click(box.getByRole('checkbox', { name: /Marcos Teles/ }))
    await user.click(box.getByRole('button', { name: 'Incluir na saída' }))
    await waitFor(() => expect(headings('Paradas')).toEqual(['Parada 1: Otávio Brandão', 'Parada 2: Helena Couto', 'Parada 3: Marcos Teles']))
    // O motivo da outra saída continua à vista.
    expect(await screen.findByText(/^Tentativa anterior, às .*: cliente ausente\.$/)).toBeInTheDocument()
  })

  it('dois atendentes na mesma saída: o segundo vê como ela está, com explicação', async () => {
    const [info, error] = [vi.spyOn(toast, 'info'), vi.spyOn(toast, 'error')]
    await render(RUN.planned)
    await stops()
    const run = runIn(RUN.planned)
    run.stops.reverse()
    run.version += 1
    await press(userEvent.setup(), 'Retirar Otávio Brandão')
    await waitFor(() => expect(info).toHaveBeenCalledWith(expect.stringMatching(/^Outra pessoa mudou esta saída/)))
    expect(headings('Paradas')).toEqual(['Parada 1: Otávio Brandão', 'Parada 2: Helena Couto'])
    expect(error).not.toHaveBeenCalled()
    expect(run.stops).toHaveLength(2)
  })

  it('troca o entregador, sai e não deixa mais mexer na lista', async () => {
    await render(RUN.planned)
    await stops()
    const user = userEvent.setup()
    await press(user, 'Trocar entregador')
    const box = within(await dialog())
    await user.selectOptions(box.getByLabelText(/Quem leva agora/), 'Carlos Lima')
    await user.click(box.getByRole('button', { name: 'Trocar entregador' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Saída de Carlos Lima' })).toBeInTheDocument()
    await press(user, 'Sair para entrega')
    await confirm(user, 'Confirmar saída')
    expect(await screen.findByRole('button', { name: 'Entregue: Helena Couto' })).toBeInTheDocument()
    expect(runIn(RUN.planned)).toMatchObject({ status: 'en_route', courier_id: courierId(1) })
    for (const name of ['Descer Helena Couto', 'Incluir entregas', 'Trocar entregador', 'Sair para entrega']) expect(screen.queryByRole('button', { name })).toBeNull()
  })

  it('outra pessoa já mandou sair: a segunda vê a saída em rota', async () => {
    const info = vi.spyOn(toast, 'info')
    await render(RUN.planned)
    await stops()
    const user = userEvent.setup()
    await press(user, 'Sair para entrega')
    Object.assign(runIn(RUN.planned), { status: 'en_route', departed_at: new Date().toISOString(), version: 2 })
    await confirm(user, 'Confirmar saída')
    await waitFor(() => expect(info).toHaveBeenCalled())
    expect(await screen.findByText('Em rota')).toBeInTheDocument()
    expect(screen.queryByRole('alertdialog')).toBeNull()
  })

  it('cancela e devolve as entregas', async () => {
    await render(RUN.planned)
    await stops()
    const user = userEvent.setup()
    await press(user, 'Cancelar saída')
    await confirm(user, 'Cancelar saída')
    expect(await screen.findByText('Cancelada')).toBeInTheDocument()
    expect(deliveryIn(5).status).toBe('pending')
  })
})

describe('RunPage — em rota', () => {
  it('diz quem marcou cada parada e separa o recebido do que falta', async () => {
    await render(RUN.enRoute)
    expect(await stops()).toEqual(['Parada 1: Igor Bastos', 'Parada 2: Sônia Prates'])
    expect(screen.getByText(/^às \d\d:\d\d, pelo link do entregador$/)).toBeInTheDocument()
    expect(screen.getByText(/120,80 já recebido, .*64,50 por receber/)).toBeInTheDocument()
  })

  it('o último desfecho encerra; o valor da não entregue sai da soma', async () => {
    await render(RUN.enRoute)
    await stops()
    const user = userEvent.setup()
    await press(user, 'Não entregue: Sônia Prates')
    const box = within(await dialog())
    await user.click(box.getByRole('radio', { name: 'Cliente recusou' }))
    await user.click(box.getByRole('button', { name: 'Marcar como não entregue' }))
    expect(await screen.findByText('Encerrada')).toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'Valor a receber' })).getByText(/^R\$\s120,80$/)).toBeInTheDocument()
    expect(screen.getByText('Não entregue: cliente recusou')).toBeInTheDocument()
    expect(screen.getByText(/, pela equipe$/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'ver as não entregues' })).toHaveAttribute('href', `/u/${IDS.centro}/entregas?estado=not_delivered`)
    expect(screen.queryByRole('heading', { name: 'Link do entregador' })).toBeNull()
  })

  it('o entregador marcou pelo link antes: a tela diz como e por quem', async () => {
    const info = vi.spyOn(toast, 'info')
    await render(RUN.enRoute)
    await stops()
    const user = userEvent.setup()
    await press(user, 'Entregue: Sônia Prates')
    const at = new Date().toISOString()
    Object.assign(deliveryIn(3), { status: 'not_delivered', not_delivered_reason: 'other', finished_at: at, version: 4 })
    const run = runIn(RUN.enRoute)
    Object.assign(run, { status: 'finished', finished_at: at, version: 4 })
    run.stops = run.stops.map((stop) =>
      stop.outcome ? stop : { ...stop, outcome: 'not_delivered', not_delivered_reason: 'other', finished_at: at, settled_by: 'courier_link' },
    )
    await confirm(user, 'Marcar como entregue')
    await waitFor(() => expect(info).toHaveBeenCalledWith(expect.stringMatching(/já estava marcada como não entregue às .*, pelo link do entregador\. Nada mudou agora\./)))
  })

  it('saída que não existe nesta unidade', async () => {
    await render('18000000-0000-4000-8000-000000000099')
    expect(await screen.findByText('Esta saída não foi encontrada nesta unidade.')).toBeInTheDocument()
  })
})

describe('RunPage — link do entregador', () => {
  const panel = () => within(screen.getByRole('region', { name: 'Link do entregador' }))

  it('gera, avisa quem vê, copia e manda pelo WhatsApp; o código só vai no fragmento', async () => {
    await render(RUN.planned)
    await stops()
    const user = userEvent.setup()
    await press(user, 'Gerar link')
    expect(await panel().findByText('Quem tiver este link vê os clientes desta saída')).toBeInTheDocument()
    const token = getDb().courierLinks.find((link) => link.run_id === RUN.planned)?.token
    const url = `${window.location.origin}/entrega#${token}`
    expect(panel().getByText(url)).toBeInTheDocument()
    await user.click(panel().getByRole('button', { name: 'Copiar link' }))
    expect(await navigator.clipboard.readText()).toBe(url)
    const share = panel().getByRole('link', { name: 'Enviar pelo WhatsApp' })
    expect(share).toHaveAttribute('href', expect.stringMatching(/^https:\/\/wa\.me\/5511988881002\?text=/))
    expect(share).toHaveAttribute('rel', 'noopener noreferrer')
    expect(JSON.stringify({ ...window.localStorage, ...window.sessionStorage })).not.toContain(token)
  })

  it('o que já existe não reaparece: só trocar ou revogar', async () => {
    await render(RUN.enRoute)
    await stops()
    const user = userEvent.setup()
    expect(await panel().findByText(/Um link vale desde/)).toBeInTheDocument()
    const before = getDb().courierLinks[0]?.token
    await user.click(panel().getByRole('button', { name: 'Trocar link' }))
    await confirm(user, 'Trocar link')
    expect(await panel().findByRole('button', { name: 'Copiar link' })).toBeInTheDocument()
    expect(getDb().courierLinks[0]?.token).not.toBe(before)
    await user.click(panel().getByRole('button', { name: 'Revogar link' }))
    await confirm(user, 'Revogar link')
    expect(await panel().findByRole('button', { name: 'Gerar link' })).toBeInTheDocument()
    expect(getDb().courierLinks).toEqual([])
  })

  it('falha ao gerar aparece no painel', async () => {
    await render(RUN.planned)
    await stops()
    await screen.findByRole('button', { name: 'Gerar link' })
    spyOnTransport().intercept((r) => (r.method === 'POST' ? { status: 500, body: { detail: 'x', type: 'internal_error' } } : undefined))
    await press(userEvent.setup(), 'Gerar link')
    expect(await panel().findByRole('alert')).toBeInTheDocument()
    expect(panel().getByRole('button', { name: 'Gerar link' })).toBeEnabled()
  })
})
