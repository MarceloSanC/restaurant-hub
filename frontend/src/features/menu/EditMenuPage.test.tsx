import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { toast } from '@/shared/ui/misc'
import { getDb, spyOnTransport } from '@/test/helpers'
import { renderPage, type TestAccount } from '@/test/render'
import { EditMenuPage } from './EditMenuPage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const PRODUCT = (n: number) => `11000000-0000-4000-8000-00000000000${n}`
const SODA = PRODUCT(6)
async function open(as: TestAccount = 'manager', before?: () => void) {
  await renderPage(<EditMenuPage />, { route: '/cardapio', path: '/cardapio', as, before })
  return userEvent.setup()
}
type User = ReturnType<typeof userEvent.setup>
async function edit(user: User, name: string) {
  await user.click(await screen.findByRole('button', { name: `Editar no cardápio: ${name}` }))
  return within(await screen.findByRole('dialog', { name: `Cardápio: ${name}` }))
}
type Dialog = Awaited<ReturnType<typeof edit>>
const fill = async (user: User, dialog: Dialog, label: string | RegExp, value: string) => {
  const field = dialog.getByRole('textbox', { name: label })
  await user.clear(field)
  if (value) await user.type(field, value)
}
const save = (user: User, dialog: Dialog) => user.click(dialog.getByRole('button', { name: 'Salvar no cardápio' }))
const inServer = (id: string) => getDb().menuItems.find((i) => i.product_id === id)
const hidden = () => screen.findByRole('list', { name: 'Fora do cardápio' })

afterEach(() => {
  setTransport(fetchTransport)
  vi.restoreAllMocks()
})

describe('EditMenuPage', () => {
  it('grava preço, descrição e ordem sobre a versão lida', async () => {
    const done = vi.spyOn(toast, 'success')
    const user = await open()
    const dialog = await edit(user, 'Refrigerante lata')
    expect(dialog.getByRole('textbox', { name: /Preço/ })).toHaveValue('7,50')
    await fill(user, dialog, /Preço/, '1.008,90')
    await fill(user, dialog, 'Descrição', 'Lata de 350 ml')
    await fill(user, dialog, 'Ordem', '3')
    const spy = spyOnTransport()
    await save(user, dialog)
    await waitFor(() => expect(done).toHaveBeenCalledWith('Refrigerante lata salvo no cardápio.'))
    expect(spy.requests.find((r) => r.method === 'PUT')?.body).toEqual({
      price: '1008.90',
      description: 'Lata de 350 ml',
      position: 3,
      on_menu: true,
      expected_version: 1,
    })
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(await screen.findByText(/R\$\s1\.008,90/)).toBeInTheDocument()
  })

  it('tira do cardápio sem perder o preço, e põe de volta', async () => {
    const done = vi.spyOn(toast, 'success')
    const user = await open()
    let dialog = await edit(user, 'Refrigerante lata')
    await user.click(dialog.getByRole('switch', { name: 'No cardápio' }))
    await save(user, dialog)
    await waitFor(() => expect(done).toHaveBeenCalledWith('Refrigerante lata salvo, fora do cardápio.'))
    await waitFor(async () => expect(within(await hidden()).getByRole('heading', { name: 'Refrigerante lata' })).toBeInTheDocument())
    expect(inServer(SODA)).toMatchObject({ on_menu: false, price: 750 })
    dialog = await edit(user, 'Refrigerante lata')
    await user.click(dialog.getByRole('switch', { name: 'No cardápio' }))
    await save(user, dialog)
    await waitFor(() => expect(inServer(SODA)).toMatchObject({ on_menu: true, price: 750, version: 3 }))
  })

  it.each([
    [/Preço/, 'doze', 'Digite o preço em reais'],
    [/Preço/, '-1', 'Digite o preço em reais'],
    [/Preço/, '100000', 'Digite o preço em reais'],
    [/Preço/, '', 'Digite o preço para pôr no cardápio'],
    ['Ordem', '10000', 'Digite um número inteiro de 0 a 9999'],
    ['Ordem', '1,5', 'Digite um número inteiro de 0 a 9999'],
  ])('%s "%s" não vai ao servidor e o campo diz por quê', async (label, value, message) => {
    const user = await open()
    const dialog = await edit(user, 'Refrigerante lata')
    await fill(user, dialog, label, value)
    const spy = spyOnTransport()
    await save(user, dialog)
    expect(await dialog.findByText(new RegExp(message))).toBeInTheDocument()
    expect(dialog.getByRole('textbox', { name: label })).toHaveAttribute('aria-invalid', 'true')
    expect(spy.requests).toEqual([])
  })

  it('outra pessoa salvou antes: mostra como ficou, mantém o que foi digitado e não apaga o resto', async () => {
    const user = await open()
    const dialog = await edit(user, 'Refrigerante lata')
    await fill(user, dialog, /Preço/, '9,00')
    Object.assign(inServer(SODA) ?? {}, { price: 800, description: 'Bem gelado', version: 2 })
    await save(user, dialog)
    expect(await dialog.findByText('Outra pessoa mudou este item enquanto você editava')).toBeInTheDocument()
    expect(dialog.getByText(/Agora ele está no cardápio, R\$\s8,00/)).toBeInTheDocument()
    expect(dialog.getByRole('textbox', { name: /Preço/ })).toHaveValue('9,00')
    expect(dialog.getByRole('textbox', { name: 'Descrição' })).toHaveValue('Bem gelado')
    expect(inServer(SODA)).toMatchObject({ price: 800 })
    await save(user, dialog)
    await waitFor(() => expect(inServer(SODA)).toMatchObject({ price: 900, description: 'Bem gelado', version: 3 }))
  })

  it('o produto que nunca entrou no cardápio está na lista de fora e nasce da versão zero', async () => {
    const user = await open('owner', () => void (getDb().menuItems = getDb().menuItems.filter((i) => i.product_id !== SODA)))
    expect(within(await hidden()).getByRole('heading', { name: 'Refrigerante lata' }).closest('li')).toHaveTextContent('Sem preço')
    const dialog = await edit(user, 'Refrigerante lata')
    await user.click(dialog.getByRole('switch', { name: 'No cardápio' }))
    await fill(user, dialog, /Preço/, '0')
    await save(user, dialog)
    await waitFor(() => expect(inServer(SODA)).toMatchObject({ price: 0, on_menu: true, version: 1 }))
  })

  it('os grupos e os produtos saem na ordem do cardápio; nome e grupo mudam no cadastro', async () => {
    const user = await open('manager', () => {
      for (const item of getDb().menuItems) item.position = item.product_id === SODA ? 0 : 5
    })
    await screen.findByRole('heading', { level: 2, name: 'No cardápio' })
    expect(screen.getAllByRole('heading', { level: 3 })[0]).toHaveTextContent('Bebidas')
    const dialog = await edit(user, 'Refrigerante lata')
    expect(dialog.getByRole('link', { name: 'cadastro do produto' })).toHaveAttribute('href', '/produtos?q=Refrigerante%20lata')
  })

  it('sem produto, manda ao cadastro', async () => {
    await open('manager', () => void (getDb().products = []))
    expect(await screen.findByRole('link', { name: 'Cadastrar produtos' })).toHaveAttribute('href', '/produtos')
  })

  it('quem não gerencia produtos não lê nem edita', async () => {
    const spy = { requests: [] as Array<{ url: string }> }
    await open('employee', () => void Object.assign(spy, spyOnTransport()))
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(spy.requests.filter((r) => r.url.includes('/menu'))).toEqual([])
  })
})
