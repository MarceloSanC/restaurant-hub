import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { getDb } from '@/test/helpers'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { CouriersPage } from './CouriersPage'
import { confirm, courierId, dialog, loseNextAnswer, press } from './testkit'

const render = (as: TestAccount = 'manager') =>
  renderPage(<CouriersPage />, { route: `/u/${IDS.centro}/entregas/entregadores`, path: '/u/:unitId/entregas/entregadores', as })
const stored = (n: number) => getDb().couriers.find((courier) => courier.courier_id === courierId(n))
const active = async () => within(await screen.findByRole('list', { name: 'Entregadores' }))

afterEach(() => {
  setTransport(fetchTransport)
  vi.restoreAllMocks()
})

describe('CouriersPage', () => {
  it('lista os da unidade, com os desativados à parte', async () => {
    await render()
    expect((await active()).getAllByRole('listitem')).toHaveLength(2)
    expect(within(screen.getByRole('region', { name: 'Desativados' })).getByText('José Antunes')).toBeInTheDocument()
    expect(screen.queryByText('Paulo Reis')).toBeNull()
  })

  it('cadastra, com o telefone conferido', async () => {
    await render()
    const user = userEvent.setup()
    await press(user, 'Novo entregador')
    const box = within(await dialog())
    await user.type(box.getByLabelText(/^Nome/), 'Ana Reis')
    await user.type(box.getByLabelText(/^Telefone/), '123')
    await user.click(box.getByRole('button', { name: 'Cadastrar' }))
    expect(await box.findByText(/Digite um telefone com DDD/)).toBeInTheDocument()
    await user.clear(box.getByLabelText(/^Telefone/))
    await user.type(box.getByLabelText(/^Telefone/), '(11) 91234-5678')
    await user.click(box.getByRole('button', { name: 'Cadastrar' }))
    expect(await (await active()).findByText('Ana Reis')).toBeInTheDocument()
  })

  it('a resposta se perde: repetir não cadastra o segundo; mudar o cadastro avisa que seria mais um', async () => {
    await render()
    const user = userEvent.setup()
    await press(user, 'Novo entregador')
    const box = within(await dialog())
    await user.type(box.getByLabelText(/^Nome/), 'Ana Reis')
    await user.type(box.getByLabelText(/^Telefone/), '(11) 91234-5678')
    loseNextAnswer()
    await user.click(box.getByRole('button', { name: 'Cadastrar' }))
    expect(await box.findByRole('alert')).toHaveTextContent('o mesmo envio não cadastra dois')
    await user.type(box.getByLabelText(/^Nome/), 'x')
    expect(box.getByRole('alert')).toHaveTextContent('pode ter sido gravado, e este seria mais um')
    await user.type(box.getByLabelText(/^Nome/), '{Backspace}')
    await user.click(box.getByRole('button', { name: 'Cadastrar' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(getDb().couriers.filter((courier) => courier.name === 'Ana Reis')).toHaveLength(1)
  })

  it('corrige; se outra pessoa mudou antes, mostra como está e salva de novo', async () => {
    await render()
    const user = userEvent.setup()
    await press(user, 'Corrigir Carlos Lima')
    const box = within(await dialog())
    Object.assign(stored(1) ?? {}, { phone: '(11) 95555-0000', version: 2 })
    await user.type(box.getByLabelText(/^Nome/), ' Filho')
    await user.click(box.getByRole('button', { name: 'Salvar' }))
    expect(await box.findByText(/está como Carlos Lima, \(11\) 95555-0000/)).toBeInTheDocument()
    await user.click(box.getByRole('button', { name: 'Salvar' }))
    await waitFor(() => expect(stored(1)).toMatchObject({ name: 'Carlos Lima Filho', phone: '(11) 98888-1001', active: true }))
  })

  it('desativa com confirmação e reativa', async () => {
    await render()
    const user = userEvent.setup()
    await press(user, 'Desativar Rita Moraes')
    await confirm(user, 'Desativar')
    await press(user, 'Reativar Rita Moraes')
    await waitFor(() => expect(stored(2)).toMatchObject({ active: true, version: 3 }))
  })

  it('RH não entra', async () => {
    await render('hr')
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})
