import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { ImportPosProductsRequest, PosImportItem } from '@/shared/api/schema'
import { getDb, spyOnTransport, type TransportSpy } from '@/test/helpers'
import { renderPage, type TestAccount } from '@/test/render'
import { ImportProductsPage } from './ImportProductsPage'
import { MAX_ITEMS, startingChoices, toRequests } from './lib/pos-import'

const PATH = '/products/pos-import'
let server: TransportSpy

async function render(as: TestAccount = 'manager', prepare: () => void = () => {}) {
  await renderPage(<ImportProductsPage />, {
    route: '/produtos/importar',
    path: '/produtos/importar',
    as,
    before: () => {
      server = spyOnTransport()
      prepare()
    },
  })
  return userEvent.setup()
}
type User = ReturnType<typeof userEvent.setup>

const row = async (name: string) => (await screen.findByRole('checkbox', { name: new RegExp(name) })).closest('li') as HTMLElement
const product = (name: string) => getDb().products.find((p) => p.name === name)
const sent = () => server.to(PATH, 'POST').map((r) => r.body as ImportPosProductsRequest)
const adjust = async (user: User, name: string) => {
  await user.click(await screen.findByRole('button', { name: `Ajustar ${name}` }))
  return row(name)
}

describe('ImportProductsPage — conferência', () => {
  it('separa o que é novo, o que já existe e o que não cabe, com o motivo', async () => {
    await render()
    expect(await screen.findByText('9 produtos no Eyemobile: 4 novos, 4 já cadastrados e 1 que não cabe.')).toBeInTheDocument()
    expect(within(await row('Água com gás')).getByText('Cadastra sem grupo')).toBeInTheDocument()
    expect(within(screen.getByRole('list', { name: 'Não cabem no cadastro' })).getByText(/passa do limite de 60 caracteres/)).toBeInTheDocument()
    expect(screen.getByText(/aqui é “Pizza calabresa”\. Nada muda/)).toBeInTheDocument()
    expect(sent()).toHaveLength(0)
  })

  it('o de mesmo nome vem ligado ao daqui, dizendo que ele só recebe o código', async () => {
    await render()
    expect(within(await row('SUCO')).getByText('Liga a “Suco de laranja”, que só recebe o código')).toBeInTheDocument()
    expect(screen.getByText('1 produto daqui recebe o código do Eyemobile')).toBeInTheDocument()
    expect(within(await row('Couvert')).getByText('Fica de fora')).toBeInTheDocument()
    expect(within(await row('Couvert')).getByRole('checkbox')).not.toBeChecked()
  })

  it('busca, marca e desmarca só os encontrados', async () => {
    const user = await render()
    await user.type(await screen.findByRole('searchbox'), 'agua')
    expect(screen.getAllByRole('checkbox')).toHaveLength(1)
    await user.click(screen.getByRole('button', { name: 'Desmarcar' }))
    expect(screen.getByRole('button', { name: 'Cadastrar 1 e ligar 1' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Marcar os encontrados' }))
    expect(screen.getByRole('button', { name: 'Cadastrar 2 e ligar 1' })).toBeInTheDocument()
    await user.type(screen.getByRole('searchbox'), 'zzz')
    expect(screen.getByText('Nenhum produto novo combina com a busca.')).toBeInTheDocument()
    await user.clear(screen.getByRole('searchbox'))
    await user.click(screen.getByRole('button', { name: 'Desmarcar' }))
    expect(screen.getByRole('button', { name: 'Marque o que trazer' })).toBeDisabled()
  })

  it('lista comprida aparece aos poucos, e o que não está à mostra também entra', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByText(/9 produtos/)
    const items = Array.from({ length: 130 }, (_, i): PosImportItem => ({ pos_code: `n${i}`, name: `Item ${i}`, active: true, status: 'new', problem: null, product: null, same_name: [] }))
    server.intercept((r) => (r.url.endsWith(PATH) && r.method === 'GET' ? { status: 200, body: { items } } : undefined))
    await user.click(screen.getByRole('button', { name: 'Desmarcar' }))
    await user.click(screen.getByRole('button', { name: 'Marcar todos' }))
    await user.click(screen.getByRole('button', { name: /^Cadastrar/ }))
    await user.click(await screen.findByRole('button', { name: 'Ler o Eyemobile de novo' }))
    expect(await screen.findByRole('button', { name: 'Cadastrar 130 produtos' })).toBeInTheDocument()
    expect(screen.getAllByRole('checkbox')).toHaveLength(100)
    await user.click(screen.getByRole('button', { name: 'Mostrar mais (30 abaixo)' }))
    expect(screen.getAllByRole('checkbox')).toHaveLength(130)
  })
})

describe('ImportProductsPage — gravar', () => {
  it('cadastra com o nome e o grupo conferidos e liga sem mudar o resto', async () => {
    const user = await render()
    const water = await adjust(user, 'Água com gás')
    await user.clear(within(water).getByRole('textbox', { name: 'Nome' }))
    expect(screen.getByText('1 produto marcado está sem nome.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Cadastrar 2 e ligar 1' })).toBeDisabled()
    await user.type(within(water).getByRole('textbox', { name: 'Nome' }), 'Água com gás 500 ml')
    await user.type(within(water).getByRole('combobox', { name: 'Grupo (opcional)' }), 'Bebidas')
    const before = { ...product('Suco de laranja') }
    await user.click(screen.getByRole('button', { name: 'Cadastrar 2 e ligar 1' }))

    expect(await screen.findByText('2 produtos cadastrados e 1 ligado')).toBeInTheDocument()
    expect(product('Água com gás 500 ml')).toMatchObject({ pos_code: '304', group: 'Bebidas' })
    expect(product('Suco de laranja')).toEqual({ ...before, pos_code: '302', version: 2 })
    await user.click(screen.getByRole('button', { name: 'Ler o Eyemobile de novo' }))
    expect(await screen.findByText(/1 novo, 7 já cadastrados/)).toBeInTheDocument()
  })

  it('dá para ligar a outro produto sem código, e cada um só uma vez', async () => {
    const user = await render('owner', () => {
      getDb().products.push({ ...product('Suco de laranja')!, id: 'agua', name: 'Agua gasosa', active: false })
    })
    const buffet = await adjust(user, 'Buffet por quilo')
    await waitFor(() => expect(within(buffet).getByRole('option', { name: 'Ligar a Agua gasosa (desativado)' })).toBeInTheDocument())
    expect(within(buffet).getByRole('option', { name: 'Ligar a Suco de laranja' })).toBeDisabled()
    await user.selectOptions(within(buffet).getByRole('combobox', { name: 'O que fazer' }), 'agua')
    const juice = await adjust(user, 'SUCO DE LARANJA')
    await user.selectOptions(within(juice).getByRole('combobox', { name: 'O que fazer' }), '')
    expect(within(juice).getByText(/Já há um produto com este nome/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Cadastrar 2 e ligar 1' }))
    await screen.findByText('2 produtos cadastrados e 1 ligado')
    expect(sent()[0]?.link).toEqual([{ pos_code: '905', product_id: 'agua' }])
  })

  it('o mesmo produto em duas linhas segura o envio, que o servidor recusaria inteiro', async () => {
    const user = await render()
    await user.click(within(await row('SUCO')).getByRole('checkbox'))
    const buffet = await adjust(user, 'Buffet por quilo')
    await waitFor(() => expect(within(buffet).getByRole('option', { name: 'Ligar a Suco de laranja' })).toBeEnabled())
    await user.selectOptions(within(buffet).getByRole('combobox', { name: 'O que fazer' }), 'Ligar a Suco de laranja')
    await user.click(screen.getByRole('button', { name: 'Marcar todos' }))
    expect(screen.getByText('“Suco de laranja” está em mais de uma linha. Deixe uma só: um produto tem um código.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^Cadastrar .* e ligar 2$/ })).toBeDisabled()
    await user.click(within(await row('SUCO')).getByRole('checkbox'))
    expect(screen.getByRole('button', { name: /^Cadastrar .* e ligar 1$/ })).toBeEnabled()
  })

  it('sem a lista de produtos daqui, o ajuste ainda mostra a quem está ligado', async () => {
    const user = await render('manager', () =>
      server.intercept((r) => (r.url.includes('/products?') ? { status: 500, body: 'erro' } : undefined)),
    )
    const juice = await adjust(user, 'SUCO DE LARANJA')
    expect(within(juice).getByRole('combobox', { name: 'O que fazer' })).toHaveDisplayValue('Ligar a Suco de laranja')
  })

  it('o que não coube volta com o motivo, e o resto entra', async () => {
    const user = await render()
    await row('Água com gás')
    // Enquanto a pessoa conferia, outra cadastrou o código 304 e deu um código ao suco.
    product('Tiramisù')!.pos_code = '304'
    product('Suco de laranja')!.pos_code = '777'
    await user.click(screen.getByRole('button', { name: 'Cadastrar 2 e ligar 1' }))
    const skipped = await screen.findByRole('list', { name: 'Ficaram de fora' })
    expect(within(skipped).getByText(/o código já é de “Tiramisù”/)).toBeInTheDocument()
    expect(within(skipped).getByText(/“Suco de laranja” já tem outro código/)).toBeInTheDocument()
    expect(screen.getByText('1 produto cadastrado')).toBeInTheDocument()
  })

  it.each([
    ['already_linked', /já estava ligado a “Suco de laranja”/],
    ['product_not_found', /não está mais no cadastro/],
    ['changed', /mudou enquanto você conferia/],
  ])('nada entrou (%s)', async (reason, message) => {
    const user = await render()
    await row('Água com gás')
    const item = { pos_code: '302', reason, product: reason === 'product_not_found' ? null : product('Suco de laranja') }
    server.intercept((r) => (r.method === 'POST' ? { status: 200, body: { created: [], linked: [], skipped: [item] } } : undefined))
    await user.click(screen.getByRole('button', { name: 'Cadastrar 2 e ligar 1' }))
    expect(await screen.findByText('Nenhum produto entrou')).toBeInTheDocument()
    expect(screen.getByText(message)).toBeInTheDocument()
  })

  it('falha ao gravar guarda a conferência e diz que repetir é seguro', async () => {
    const user = await render()
    await row('Água com gás')
    server.intercept((r) => (r.method === 'POST' ? { status: 500, body: 'erro' } : undefined))
    await user.click(screen.getByRole('button', { name: 'Cadastrar 2 e ligar 1' }))
    expect(await screen.findByText(/repetir não duplica nada/)).toBeInTheDocument()
    // O pedido pode ter entrado antes da falha: a lista de produtos é relida.
    await waitFor(() => expect(server.to('/products', 'GET')).toHaveLength(2))
    server.clearIntercept()
    await user.click(screen.getByRole('button', { name: 'Cadastrar 2 e ligar 1' }))
    expect(await screen.findByText('2 produtos cadastrados e 1 ligado')).toBeInTheDocument()
  })
})

describe('ImportProductsPage — o Eyemobile não entregou', () => {
  const disconnect = () => {
    getDb().posConnections = []
  }

  it('não ligado: o dono é levado à configuração', async () => {
    await render('owner', disconnect)
    expect(await screen.findByText('O Eyemobile não está ligado')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Abrir Configurações › Eyemobile' })).toHaveAttribute('href', '/configuracoes/eyemobile')
  })

  it('não ligado: o gerente sabe com quem falar', async () => {
    await render('manager', disconnect)
    expect(await screen.findByText(/é o dono, em Configurações › Eyemobile/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Abrir Configurações/ })).toBeNull()
  })

  it.each([
    [503, 'pos_unavailable', /Não deu para ler o Eyemobile agora: falha\. Tente/],
    [502, 'pos_unexpected_answer', /não reconhece/],
  ])('%s: diz o que houve e lê de novo', async (status, code, message) => {
    const user = await render('manager', () => {})
    await row('Água com gás')
    server.intercept((r) => (r.url.endsWith(PATH) && r.method === 'GET' ? { status, body: { detail: 'falha', type: 'catalog_error', code } } : undefined))
    await user.click(screen.getByRole('button', { name: 'Cadastrar 2 e ligar 1' }))
    await user.click(await screen.findByRole('button', { name: 'Ler o Eyemobile de novo' }))
    expect(await screen.findByText(message)).toBeInTheDocument()
    server.clearIntercept()
    await user.click(screen.getByRole('button', { name: 'Tentar novamente' }))
    expect(await screen.findByText(/9 produtos no Eyemobile/)).toBeInTheDocument()
  })

  it.each([
    [[], 'O Eyemobile não tem nenhum produto'],
    [[{ pos_code: '1', name: 'A', active: true, status: 'invalid', problem: 'não cabe', product: null, same_name: [] }], 'Nada novo no Eyemobile'],
  ])('sem nada a trazer', async (items, title) => {
    const user = await render('manager')
    await row('Água com gás')
    server.intercept((r) => (r.url.endsWith(PATH) && r.method === 'GET' ? { status: 200, body: { items } } : undefined))
    await user.click(screen.getByRole('button', { name: 'Cadastrar 2 e ligar 1' }))
    await user.click(await screen.findByRole('button', { name: 'Ler o Eyemobile de novo' }))
    expect(await screen.findByText(title)).toBeInTheDocument()
  })

  it('RH não importa', async () => {
    await render('hr')
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(server.to(PATH)).toHaveLength(0)
  })
})

describe('ponto de partida e pedidos', () => {
  const mine = { id: 'p1', name: 'Café', group: null, pos_code: null, active: true, version: 1 }
  const item = (pos_code: string, same_name = [mine], active = true): PosImportItem => ({ pos_code, name: 'Café', active, status: 'new', problem: null, product: null, same_name })

  it('um produto daqui só é sugerido para um código; com dois candidatos, a pessoa escolhe', () => {
    const choices = startingChoices([item('1'), item('2'), item('3', [mine, { ...mine, id: 'p2' }]), item('4', [], false)])
    expect(choices['1']).toMatchObject({ picked: true, productId: 'p1' })
    for (const code of ['2', '3', '4']) expect(choices[code]).toMatchObject({ picked: false, productId: '' })
  })

  it('acima do teto do servidor, vai em mais de um pedido', () => {
    const items = Array.from({ length: MAX_ITEMS + 1 }, (_, i) => item(String(i), []))
    expect(toRequests(items, startingChoices(items)).map((r) => r.create.length)).toEqual([MAX_ITEMS, 1])
  })
})
