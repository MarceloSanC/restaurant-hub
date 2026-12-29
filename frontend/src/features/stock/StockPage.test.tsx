import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { StockEntry } from '@/shared/api/schema'
import { addDays, todayIn } from '@/shared/lib/datetime'
import { formatDate } from '@/shared/lib/format'
import { getTransport, setTransport, type TransportRequest, type TransportResponse } from '@/shared/api/transport'
import { getServerDb, IDS, renderPage, type TestAccount } from '@/test/render'
import { StockPage } from './StockPage'

// Modo LIVE: rota ainda marcada como prevista falharia com "em desenvolvimento"; o mock com o
// contrato real responde.
const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const BASE = `/u/${IDS.centro}/estoque`
const render = (as: TestAccount = 'manager', { query = '', scenario = 'nominal' as 'nominal' | 'empty', unit = IDS.centro } = {}) =>
  renderPage(<StockPage />, { route: `/u/${unit}/estoque${query}`, path: '/u/:unitId/estoque', as, scenario })

/** Rota do insumo no servidor (id = ordem na semente), para ler o livro ou lançar como outra pessoa. */
const ledger = (n: number) => `/units/${IDS.centro}/stock/12000000-0000-4000-8000-00000000000${n}`
const entriesOf = (n: number) => apiFetch<StockEntry[]>(`${ledger(n)}/entries`)
const TOMATO = 1
const OREGANO = 5
const VANILLA = 8

const card = (name: string) => screen.getByRole('heading', { level: 2, name }).closest('li') as HTMLElement
const names = () => within(screen.getByRole('list', { name: 'Insumos' })).getAllByRole('heading').map((h) => h.textContent)
const ready = () => screen.findByRole('list', { name: 'Insumos' })

/** Troca a resposta de uma rota; `passThrough` grava antes de responder (a resposta que se perde). */
function intercept(match: (request: TransportRequest) => boolean, respond: () => TransportResponse, passThrough = false): void {
  const real = getTransport()
  setTransport(async (request) => {
    if (!match(request)) return real(request)
    if (passThrough) await real(request)
    return respond()
  })
}

async function openMovement(user: ReturnType<typeof userEvent.setup>, label: string) {
  await ready()
  await user.click(screen.getByRole('button', { name: label }))
  return screen.findByRole('dialog')
}

async function openHistory(user: ReturnType<typeof userEvent.setup>, name: string) {
  await ready()
  await user.click(screen.getByRole('button', { name: `Histórico de ${name}` }))
  const sheet = await screen.findByRole('dialog')
  await waitFor(() => expect(sheet.querySelector('[aria-busy="true"]')).toBeNull())
  return sheet
}

describe('StockPage — lista', () => {
  it('mostra cada insumo com o saldo da unidade, em ordem alfabética do português', async () => {
    await render()
    await ready()
    expect(names()).toEqual([
      'Azeite de oliva',
      'Essência de baunilha',
      'Farinha de trigo tipo 00 importada, saco de papel de 25 kg',
      'Guardanapo',
      'Limão',
      'Muçarela',
      'Orégano',
      'Tomate italiano',
    ])
    expect(within(card('Tomate italiano')).getByText('22,5 kg')).toBeInTheDocument()
    expect(within(card('Guardanapo')).getByText('1.240 peças')).toBeInTheDocument()
    expect(screen.getByText('8 insumos')).toBeInTheDocument()
    expect(screen.queryByText('Prévia')).toBeNull()
  })

  it('saldo negativo fica marcado por texto, não só pela cor, e tem filtro próprio', async () => {
    await render()
    await ready()
    expect(within(card('Muçarela')).getByText('Negativo')).toBeInTheDocument()
    expect(within(card('Muçarela')).getByText('-1,25 kg')).toBeInTheDocument()
    expect(screen.getAllByText('Negativo')).toHaveLength(1)
    await userEvent.click(screen.getByRole('switch', { name: 'Só saldo negativo (1)' }))
    expect(names()).toEqual(['Muçarela'])
    expect(screen.getByText('1 de 8 insumos')).toBeInTheDocument()
  })

  it('busca sem acento nem caixa; sem resultado, oferece limpar', async () => {
    const user = userEvent.setup()
    await render()
    await ready()
    const search = screen.getByRole('searchbox', { name: 'Buscar insumo' })
    await user.type(search, 'OREGANO')
    expect(names()).toEqual(['Orégano'])
    await user.clear(search)
    await user.type(search, 'picanha')
    expect(screen.getByText('Nenhum insumo encontrado')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Limpar filtros' }))
    expect(names()).toHaveLength(8)
  })

  it('leva à baixa do dia e à reposição, com quantos há para repor; com Vendas desligado, sem a baixa', async () => {
    const { unmount } = await render()
    await ready()
    expect(await screen.findByRole('link', { name: 'Baixa do dia' })).toHaveAttribute('href', `${BASE}/baixa`)
    expect(await screen.findByRole('link', { name: 'Reposição (2)' })).toHaveAttribute('href', `${BASE}/reposicao`)
    unmount()
    await renderPage(<StockPage />, { route: BASE, path: '/u/:unitId/estoque', as: 'manager', modules: { pos: false } })
    expect(await screen.findByRole('link', { name: 'Reposição (2)' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Baixa do dia' })).toBeNull()
  })

  it('o saldo é de cada unidade', async () => {
    await render('owner', { unit: IDS.shopping })
    await ready()
    expect(within(card('Tomate italiano')).getByText('8 kg')).toBeInTheDocument()
    expect(within(card('Muçarela')).getByText('0 kg')).toBeInTheDocument()
  })

  it('restaurante sem insumo: convida a cadastrar e não oferece a contagem', async () => {
    const user = userEvent.setup()
    await render('manager', { scenario: 'empty' })
    expect(await screen.findByText('Nenhum insumo ainda')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Contar estoque' })).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Novo insumo' }))
    await user.type(await screen.findByLabelText(/Nome do insumo/), 'Tomate')
    await user.selectOptions(screen.getByLabelText(/Contado em/), 'kg')
    await user.click(screen.getByRole('button', { name: 'Cadastrar insumo' }))
    await ready()
    expect(within(card('Tomate')).getByText('0 kg')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Contar estoque' })).toHaveAttribute('href', `${BASE}/contagem`)
  })

  it.each(['hr', 'employee'] as const)('%s recebe "Acesso negado"', async (role) => {
    await render(role)
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Novo insumo' })).toBeNull()
  })
})

describe('StockPage — entrada, perda e contagem', () => {
  it('entrada soma ao saldo e a prévia mostra no que ele vira', async () => {
    const user = userEvent.setup()
    await render()
    const dialog = await openMovement(user, 'Entrada: Tomate italiano')
    await user.type(within(dialog).getByLabelText(/Quanto chegou/), '7,5')
    expect(dialog).toHaveTextContent('Saldo agora: 22,5 kg · depois: 30 kg')
    await user.type(within(dialog).getByLabelText(/Observação/), 'Feira')
    await user.click(within(dialog).getByRole('button', { name: 'Lançar entrada' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(await within(card('Tomate italiano')).findByText('30 kg')).toBeInTheDocument()
    expect((await entriesOf(TOMATO))[0]).toMatchObject({ kind: 'receipt', delta: '7.500', note: 'Feira', recorded_by: IDS.users.manager })
  })

  it('perda maior que o saldo é aceita e deixa o saldo negativo', async () => {
    const user = userEvent.setup()
    await render()
    const dialog = await openMovement(user, 'Perda: Azeite de oliva')
    await user.type(within(dialog).getByLabelText(/Quanto se perdeu/), '10')
    await user.click(within(dialog).getByRole('button', { name: 'Lançar perda' }))
    expect(await within(card('Azeite de oliva')).findByText('-0,25 L')).toBeInTheDocument()
    expect(within(card('Azeite de oliva')).getByText('Negativo')).toBeInTheDocument()
  })

  it('contagem aceita zero e substitui o saldo', async () => {
    const user = userEvent.setup()
    await render()
    const dialog = await openMovement(user, 'Contar: Muçarela')
    await user.type(within(dialog).getByLabelText(/Quanto há agora/), '0')
    expect(dialog).toHaveTextContent('diferença de +1,25 kg')
    await user.click(within(dialog).getByRole('button', { name: 'Salvar contagem' }))
    expect(await within(card('Muçarela')).findByText('0 kg')).toBeInTheDocument()
    expect(screen.queryByText('Negativo')).toBeNull()
  })

  it('quantidade inválida não sai da tela', async () => {
    const user = userEvent.setup()
    await render()
    const dialog = await openMovement(user, 'Entrada: Orégano')
    await user.type(within(dialog).getByLabelText(/Quanto chegou/), '1,5{Enter}')
    expect(await within(dialog).findByText('Em g a quantidade é um número inteiro.')).toBeInTheDocument()
    expect(await entriesOf(OREGANO)).toHaveLength(1)
  })

  it.each([
    ['Entrada', 'receipts', /Quanto chegou/, '27,5 kg'],
    ['Perda', 'losses', /Quanto se perdeu/, '17,5 kg'],
  ])('%s: a resposta se perde, o saldo é relido, e repetir não lança em dobro', async (title, route, field, balance) => {
    const user = userEvent.setup()
    await render()
    const dialog = await openMovement(user, `${title}: Tomate italiano`)
    const real = getTransport()
    const before = (await entriesOf(TOMATO)).length
    intercept(
      ({ method, url }) => method === 'POST' && url.endsWith(`/${route}`),
      () => ({ status: 500, body: { detail: 'erro interno', type: 'internal_error' } }),
      true,
    )
    const submit = within(dialog).getByRole('button', { name: `Lançar ${title.toLowerCase()}` })
    await user.type(within(dialog).getByLabelText(field), '5')
    await user.click(submit)
    expect(await within(dialog).findByText(/o mesmo envio não conta duas vezes/)).toBeInTheDocument()
    expect(within(dialog).getByLabelText(field)).toHaveValue('5')
    // Entrou apesar do erro: o saldo do próprio diálogo mostra.
    await waitFor(() => expect(dialog).toHaveTextContent(`Saldo agora: ${balance}`))
    setTransport(real)
    await user.click(submit)
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(within(card('Tomate italiano')).getByText(balance)).toBeInTheDocument()
    expect(await entriesOf(TOMATO)).toHaveLength(before + 1)
  })

  it('mudar o que foi digitado depois da dúvida é outro lançamento, e a tela avisa que ele soma', async () => {
    const user = userEvent.setup()
    await render()
    const dialog = await openMovement(user, 'Entrada: Tomate italiano')
    const real = getTransport()
    intercept(({ url }) => url.endsWith('/receipts'), () => ({ status: 500, body: null }), true)
    await user.type(within(dialog).getByLabelText(/Quanto chegou/), '5')
    await user.click(within(dialog).getByRole('button', { name: 'Lançar entrada' }))
    await within(dialog).findByText(/o mesmo envio não conta duas vezes/)
    await user.type(within(dialog).getByLabelText(/Observação/), 'Feira')
    expect(within(dialog).getByRole('alert')).toHaveTextContent(/pode ter sido gravado, e este soma a ele/)
    setTransport(real)
    await user.click(within(dialog).getByRole('button', { name: 'Lançar entrada' }))
    expect(await within(card('Tomate italiano')).findByText('32,5 kg')).toBeInTheDocument()
  })
})

describe('StockPage — histórico e estorno', () => {
  it('mostra o que, quanto, quem e quando, do mais recente para o mais antigo', async () => {
    const user = userEvent.setup()
    await render()
    const sheet = await openHistory(user, 'Tomate italiano')
    const rows = within(within(sheet).getByRole('list', { name: 'Histórico' })).getAllByRole('listitem')
    expect(rows).toHaveLength(4)
    expect(rows[0]).toHaveTextContent(/nº 4.*Entrada.*\+10 kg.*Saldo depois: 22,5 kg/)
    // A entrada da semente é do dono, que o gerente não enxerga na lista de contas: o nome vem no lançamento.
    expect(within(rows[0] as HTMLElement).getByText('Sílvio Barros')).toBeInTheDocument()
    expect(rows[1]).toHaveTextContent(/nº 3.*Contagem.*12,5 kg.*Diferença de -6 kg.*Você/)
    expect(rows[2]).toHaveTextContent('Amassados na entrega')
    expect(rows[0]?.querySelector('time')).toHaveAttribute('datetime')
  })

  it('a baixa da venda aparece com o dia, leva a ele e não se estorna sozinha', async () => {
    const user = userEvent.setup()
    await render()
    await ready()
    const day = addDays(todayIn('America/Sao_Paulo'), -1)
    const [sold] = getServerDb().salesDays
    if (!sold) throw new Error('sem venda na semente')
    const pizza = { product_code: '101', product_name: 'Pizza margherita', quantity: '10.000', amount: 49900 }
    getServerDb().salesDays = [{ ...sold, unit_id: IDS.centro, day, products: [pizza] }]
    await apiFetch(`/units/${IDS.centro}/sales-depletions/${day}`, { method: 'PUT' })

    const sheet = await openHistory(user, 'Muçarela')
    const [row] = within(within(sheet).getByRole('list', { name: 'Histórico' })).getAllByRole('listitem') as [HTMLElement]
    expect(row).toHaveTextContent(`Venda de ${formatDate(day)}-1,8 kg`)
    expect(within(row).getByRole('link', { name: `Ver a baixa de ${formatDate(day)}` })).toHaveAttribute('href', `${BASE}/baixa?dia=${day}`)
    expect(within(row).queryByRole('button')).toBeNull()
  })

  it('mostra o ponto de reposição do insumo e deixa mudar ali', async () => {
    const user = userEvent.setup()
    await render()
    const sheet = await openHistory(user, 'Tomate italiano')
    expect(await within(sheet).findByText('Repor quando chegar a 30 kg')).toBeInTheDocument()
    await user.click(within(sheet).getByRole('button', { name: 'Mudar ponto' }))
    const field = await screen.findByLabelText(/Repor quando o saldo/)
    await user.clear(field)
    await user.type(field, '12,5')
    await user.click(screen.getByRole('button', { name: 'Salvar ponto' }))
    expect(await screen.findByText('Repor quando chegar a 12,5 kg')).toBeInTheDocument()
  })

  it('conta sem nome: diz que falta o nome, sem mostrar o id nem o e-mail', async () => {
    const user = userEvent.setup()
    await render('owner')
    for (const account of getServerDb().users) if (account.id === IDS.users.manager) account.name = null
    const sheet = await openHistory(user, 'Muçarela')
    expect((await within(sheet).findAllByText('Nome não informado')).length).toBeGreaterThan(0)
    expect(sheet).not.toHaveTextContent(IDS.users.manager)
    expect(sheet).not.toHaveTextContent('gerente@bellavista.dev')
  })

  it('estorna o que veio depois da última contagem, uma vez; o de antes não oferece', async () => {
    const user = userEvent.setup()
    await render()
    const sheet = await openHistory(user, 'Tomate italiano')
    expect(within(sheet).getAllByRole('button', { name: /^Estornar/ })).toHaveLength(1)
    await user.click(within(sheet).getByRole('button', { name: 'Estornar entrada nº 4' }))
    await user.click(await screen.findByRole('button', { name: 'Estornar entrada' }))
    expect(await within(sheet).findByText('Estorno do nº 4')).toBeInTheDocument()
    expect(within(sheet).getByText('Estornado')).toBeInTheDocument()
    expect(within(sheet).queryByRole('button', { name: /^Estornar/ })).toBeNull()
    expect(sheet).toHaveTextContent('Saldo: 12,5 kg')
  })

  it('outra pessoa contou antes do estorno: explica a recusa em português', async () => {
    const user = userEvent.setup()
    await render()
    const sheet = await openHistory(user, 'Orégano')
    await apiFetch(`${ledger(OREGANO)}/counts`, { method: 'POST', body: { counted_quantity: '1400' } })
    await user.click(within(sheet).getByRole('button', { name: 'Estornar entrada nº 1' }))
    await user.click(await screen.findByRole('button', { name: 'Estornar entrada' }))
    expect(await screen.findByText(/Depois deste lançamento houve uma contagem/)).toBeInTheDocument()
    // Fechar relê o histórico: a contagem aparece e o estorno deixa de ser oferecido.
    await user.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(await within(sheet).findByText('Contagem')).toBeInTheDocument()
    expect(within(sheet).queryByRole('button', { name: /^Estornar/ })).toBeNull()
  })

  it('histórico longo vem em páginas, sem buraco nem repetição', async () => {
    const user = userEvent.setup()
    await render()
    await ready()
    for (let i = 0; i < 51; i++) await apiFetch(`${ledger(VANILLA)}/receipts`, { method: 'POST', body: { quantity: '1' } })
    const sheet = await openHistory(user, 'Essência de baunilha')
    const rows = () => within(within(sheet).getByRole('list', { name: 'Histórico' })).getAllByRole('listitem')
    expect(rows()).toHaveLength(50)
    await user.click(within(sheet).getByRole('button', { name: 'Ver lançamentos mais antigos' }))
    await waitFor(() => expect(rows()).toHaveLength(51))
    expect(rows().at(-1)).toHaveTextContent('nº 1')
    expect(within(sheet).queryByRole('button', { name: 'Ver lançamentos mais antigos' })).toBeNull()
  })

  it('o histórico abre pelo link', async () => {
    await render('manager', { query: '?insumo=12000000-0000-4000-8000-000000000001' })
    expect(await screen.findByRole('dialog', { name: 'Tomate italiano' })).toBeInTheDocument()
  })
})

describe('StockPage — cadastro do insumo', () => {
  it('nome repetido: explica e guarda o que foi digitado', async () => {
    const user = userEvent.setup()
    await render()
    await ready()
    await user.click(screen.getByRole('button', { name: 'Novo insumo' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText(/Nome do insumo/), 'Muçarela')
    await user.selectOptions(within(dialog).getByLabelText(/Contado em/), 'kg')
    await user.click(within(dialog).getByRole('button', { name: 'Cadastrar insumo' }))
    expect(await within(dialog).findByText(/Já existe um insumo com este nome/)).toBeInTheDocument()
    expect(within(dialog).getByLabelText(/Nome do insumo/)).toHaveValue('Muçarela')
  })

  it('o dono renomeia; o gerente não vê o botão', async () => {
    const user = userEvent.setup()
    const view = await render('manager')
    expect(within(await openHistory(user, 'Limão')).queryByRole('button', { name: 'Renomear' })).toBeNull()
    view.unmount()

    await render('owner')
    const sheet = await openHistory(user, 'Limão')
    await user.click(within(sheet).getByRole('button', { name: 'Renomear' }))
    const field = await screen.findByLabelText(/Nome do insumo/)
    await user.clear(field)
    await user.type(field, 'Limão taiti')
    await user.click(screen.getByRole('button', { name: 'Renomear insumo' }))
    expect(await screen.findByRole('dialog', { name: 'Limão taiti' })).toBeInTheDocument()
  })

  it('apagar só aparece sem lançamento na unidade, e tira o insumo da lista', async () => {
    const user = userEvent.setup()
    await render()
    const used = await openHistory(user, 'Limão')
    expect(within(used).queryByRole('button', { name: 'Apagar' })).toBeNull()
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())

    const sheet = await openHistory(user, 'Essência de baunilha')
    await user.click(within(sheet).getByRole('button', { name: 'Apagar' }))
    await user.click(await screen.findByRole('button', { name: 'Apagar insumo' }))
    await waitFor(() => expect(names()).not.toContain('Essência de baunilha'))
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('com lançamento em outra unidade, a recusa diz por quê', async () => {
    const user = userEvent.setup()
    await render('owner', { unit: IDS.shopping })
    const sheet = await openHistory(user, 'Orégano')
    await user.click(within(sheet).getByRole('button', { name: 'Apagar' }))
    await user.click(await screen.findByRole('button', { name: 'Apagar insumo' }))
    expect(await screen.findByText(/já tem lançamentos em alguma unidade/)).toBeInTheDocument()
  })

  it('usado em ficha técnica, a recusa nomeia os produtos', async () => {
    const user = userEvent.setup()
    await render('owner', { unit: IDS.shopping })
    const sheet = await openHistory(user, 'Muçarela')
    await user.click(within(sheet).getByRole('button', { name: 'Apagar' }))
    await user.click(await screen.findByRole('button', { name: 'Apagar insumo' }))
    expect(await screen.findByText(/na ficha técnica de Lasanha à bolonhesa, Pizza margherita\. Tire-o da ficha/)).toBeInTheDocument()
  })
})
