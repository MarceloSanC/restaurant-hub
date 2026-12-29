import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { PosConnection } from '@/shared/api/schema'
import { spyOnTransport } from '@/test/helpers'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { EyemobileSettingsPage } from './EyemobileSettingsPage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const render = (as: TestAccount = 'owner') => renderPage(<EyemobileSettingsPage />, { route: '/configuracoes/eyemobile', as })
const units = () => screen.findByRole('list', { name: 'Unidades' })
const unitRow = async (name: string) => (within(await units()).getByText(name, { exact: true }).closest('li')) as HTMLElement
const connection = () => apiFetch<PosConnection>('/pos/connection')
const refuse = (status: number, code: string) => ({ status, body: { detail: 'texto do servidor', type: 'pos_error', code } })

afterEach(() => vi.restoreAllMocks())

describe('EyemobileSettingsPage: chaves', () => {
  it('chave gravada nunca aparece; trocar exige as duas de novo e limpa os campos', async () => {
    const user = userEvent.setup()
    await render()
    expect(await screen.findByText(/Chaves gravadas em/)).toBeInTheDocument()
    expect(screen.queryByLabelText(/Chave de acesso/)).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Trocar chaves' }))
    const access = screen.getByLabelText(/Chave de acesso/)
    expect(access).toHaveValue('')
    expect(access).toHaveAttribute('type', 'password')
    await user.type(access, 'nova-chave-1')
    await user.click(screen.getByRole('button', { name: 'Trocar chaves' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Cole a chave.')
    expect(screen.getByLabelText(/Chave secreta/)).toHaveFocus()

    const spy = spyOnTransport()
    await user.type(screen.getByLabelText(/Chave secreta/), 'novo-segredo-2')
    await user.click(screen.getByRole('button', { name: 'Trocar chaves' }))
    await waitFor(() => expect(screen.queryByLabelText(/Chave secreta/)).not.toBeInTheDocument())
    expect(spy.to('/pos/connection/credentials', 'PUT').map((r) => r.body)).toEqual([{ access_key: 'nova-chave-1', secret_key: 'novo-segredo-2' }])
    expect(document.body.innerHTML).not.toMatch(/nova-chave-1|novo-segredo-2/)
    await user.click(screen.getByRole('button', { name: 'Trocar chaves' }))
    expect(screen.getByLabelText(/Chave secreta/)).toHaveValue('')
  })

  it('apagar pede confirmação; sem chave, as ligações continuam e dá para gravar de novo', async () => {
    const user = userEvent.setup()
    await render()
    await user.click(await screen.findByRole('button', { name: 'Apagar chaves' }))
    const dialog = screen.getByRole('alertdialog')
    expect((await connection()).connected).toBe(true)
    await user.click(within(dialog).getByRole('button', { name: 'Apagar chaves' }))
    expect(await screen.findByRole('button', { name: 'Gravar chaves' })).toBeInTheDocument()
    expect(screen.getByText('Grave as chaves para escolher as lojas')).toBeInTheDocument()
    const row = await unitRow('Centro')
    expect(row).toHaveTextContent('Ligada à loja Bella Vista Centro')
    expect(within(row).queryByRole('combobox')).not.toBeInTheDocument()

    await user.type(screen.getByLabelText(/Chave de acesso/), 'a')
    await user.type(screen.getByLabelText(/Chave secreta/), 'b')
    await user.click(screen.getByRole('button', { name: 'Gravar chaves' }))
    expect(await screen.findByText(/Chaves gravadas em/)).toBeInTheDocument()
    expect(within(await unitRow('Centro')).getByRole('combobox')).toHaveValue('loja-1')
  })

  it('recusa ao gravar mantém o formulário, com a causa pelo código', async () => {
    const user = userEvent.setup()
    await render()
    await user.click(await screen.findByRole('button', { name: 'Trocar chaves' }))
    spyOnTransport().intercept((request) => (request.method === 'PUT' ? refuse(503, 'credential_encryption_not_configured') : undefined))
    await user.type(screen.getByLabelText(/Chave de acesso/), 'a')
    await user.type(screen.getByLabelText(/Chave secreta/), 'b')
    await user.click(screen.getByRole('button', { name: 'Trocar chaves' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/não está pronto para guardar as chaves/)
    expect(screen.getByLabelText(/Chave secreta/)).toHaveValue('b')
  })
})

describe('EyemobileSettingsPage: lojas', () => {
  it('liga a unidade a uma loja; a de outra unidade não se escolhe, e a inativa é avisada', async () => {
    const user = userEvent.setup()
    await render()
    const row = await unitRow('Shopping Norte')
    expect(row).toHaveTextContent('Sem loja ligada')
    const select = await within(row).findByRole('combobox', { name: 'Loja de Shopping Norte' })
    expect(within(select).getByRole('option', { name: 'Bella Vista Centro (ligada a Centro)' })).toBeDisabled()
    expect(within(select).getByRole('option', { name: 'Quiosque da praia (inativa)' })).toBeEnabled()
    expect(within(row).getByRole('button', { name: 'Ligar loja a Shopping Norte' })).toBeDisabled()

    await user.selectOptions(select, 'loja-2')
    await user.click(within(row).getByRole('button', { name: 'Ligar loja a Shopping Norte' }))
    await waitFor(async () => expect(await unitRow('Shopping Norte')).toHaveTextContent('Ligada à loja Bella Vista Shopping Norte'))
    expect((await connection()).links.map((l) => [l.unit_id, l.shop_id])).toEqual(expect.arrayContaining([[IDS.shopping, 'loja-2']]))
  })

  it('desligar pede confirmação', async () => {
    const user = userEvent.setup()
    await render()
    await user.click(within(await unitRow('Centro')).getByRole('button', { name: 'Desligar a loja de Centro' }))
    const dialog = screen.getByRole('alertdialog', { name: 'Desligar Centro da loja Bella Vista Centro?' })
    await user.click(within(dialog).getByRole('button', { name: 'Desligar loja' }))
    await waitFor(async () => expect(await unitRow('Centro')).toHaveTextContent('Sem loja ligada'))
    expect((await connection()).links).toEqual([])
  })

  it('chaves recusadas pelo Eyemobile: diz a causa, deixa desligar e tentar de novo', async () => {
    const user = userEvent.setup()
    await render()
    const spy = spyOnTransport()
    let refused = true
    spy.intercept((request) => (refused && request.url.includes('/pos/shops') ? refuse(409, 'sales_feed_credentials_refused') : undefined))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/recusou as chaves gravadas/)
    const row = await unitRow('Centro')
    expect(within(row).queryByRole('combobox')).not.toBeInTheDocument()
    expect(within(row).getByRole('button', { name: 'Desligar a loja de Centro' })).toBeInTheDocument()
    refused = false
    await user.click(within(alert).getByRole('button', { name: 'Tentar de novo' }))
    expect(await within(await unitRow('Centro')).findByRole('combobox')).toBeInTheDocument()
  })

  it('loja que saiu da conta: avisa e pede outra', async () => {
    await render()
    spyOnTransport().intercept((request) =>
      request.url.includes('/pos/shops') ? { status: 200, body: { shops: [{ shop_id: 'loja-9', name: 'Outra', active: true }] } } : undefined,
    )
    expect(await screen.findByText(/não está mais na conta do Eyemobile/)).toBeInTheDocument()
  })
})

describe('EyemobileSettingsPage: papel', () => {
  it.each(['manager', 'hr'] as const)('%s: acesso negado, sem pedir a ligação', async (role) => {
    await render(role)
    const spy = spyOnTransport()
    expect(await screen.findByRole('alert')).toHaveTextContent('Acesso negado')
    expect(spy.requests.filter((request) => request.url.includes('/pos/'))).toEqual([])
  })
})
