import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { SalesMonth } from '@/shared/api/schema'
import { spyOnTransport } from '@/test/helpers'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { ImportSalesPage } from './ImportSalesPage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const HEADER = 'dia;codigo;nome;quantidade;valor_total'
const csv = (...lines: string[]) => new File([[HEADER, ...lines].join('\r\n')], 'venda.csv', { type: 'text/csv' })
const render = (as: TestAccount = 'manager') =>
  renderPage(<ImportSalesPage />, { route: `/u/${IDS.centro}/vendas/importar`, path: '/u/:unitId/vendas/importar', as })
const picker = () => screen.findByLabelText(/Escolher (outro )?arquivo/)
const rows = (name: string) => within(screen.getByRole('list', { name })).getAllByRole('listitem').map((li) => li.textContent?.replace(/\s/g, ' '))
const december = async () => new Map((await apiFetch<SalesMonth>(`/units/${IDS.centro}/sales`, { query: { month: '2026-12' } })).days.map((d) => [d.day, d.amount]))

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-18T15:00:00Z') })
})
afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('ImportSalesPage', () => {
  it('avisa o dia que será substituído, com o total de agora e o novo, e só grava depois do clique', async () => {
    const user = userEvent.setup()
    await render()
    await user.upload(await picker(), csv('16/12/2026;101;Pizza margherita;2;99,80', '15/12/2026;101;Pizza margherita;1;49,90', '14/12/2026;101;Pizza;1;10'))
    expect(await screen.findByText('2 dias já têm venda gravada')).toBeInTheDocument()
    expect(rows('O que será gravado')).toEqual([
      expect.stringMatching(/14\/12\/2026Substituiagora sem venda → R\$ 10,00$/),
      expect.stringMatching(/15\/12\/2026NovoR\$ 49,90$/),
      expect.stringMatching(/16\/12\/2026Substituiagora R\$ 1\.827,28 → R\$ 99,80$/),
    ])
    expect((await december()).get('2026-12-16')).toBe('1827.28')

    await user.click(screen.getByRole('button', { name: 'Importar e substituir 2 dias' }))
    expect(await screen.findByText('Venda de 3 dias gravada')).toBeInTheDocument()
    expect(rows('O que foi gravado')).toEqual([
      expect.stringMatching(/Substituídoera sem venda → R\$ 10,00$/),
      expect.stringMatching(/GravadoR\$ 49,90$/),
      expect.stringMatching(/Substituídoera R\$ 1\.827,28 → R\$ 99,80$/),
    ])
    expect((await december()).get('2026-12-16')).toBe('99.80')
    expect(screen.getByRole('link', { name: 'Ver vendas' })).toHaveAttribute('href', `/u/${IDS.centro}/vendas?mes=2026-12`)
  })

  it('só dias novos: nenhum aviso de substituição', async () => {
    const user = userEvent.setup()
    await render('owner')
    await user.upload(await picker(), csv('15/12/2026;101;Pizza;1;49,90'))
    expect(await screen.findByRole('button', { name: 'Importar 1 dia' })).toBeInTheDocument()
    expect(screen.queryByText(/venda gravada/)).not.toBeInTheDocument()
  })

  it('arquivo com defeito: cada linha, coluna e motivo; nada gravado; o corrigido entra', async () => {
    const user = userEvent.setup()
    await render()
    await user.upload(await picker(), csv('16/12/2026;101;Pizza;2;99,80', '31/02/2026;;Pizza;1;5'))
    await user.click(await screen.findByRole('button', { name: 'Importar arquivo' }))
    expect(await screen.findByText('2 problemas no arquivo. Nada foi gravado.')).toBeInTheDocument()
    expect(rows('Linhas a corrigir')).toEqual(['Linha 3, diaa data não existe no calendário', 'Linha 3, codigonão pode ser vazio'])
    expect((await december()).get('2026-12-16')).toBe('1827.28')

    await user.upload(await picker(), csv('15/12/2026;101;Pizza;1;5'))
    expect(screen.queryByRole('list', { name: 'Linhas a corrigir' })).not.toBeInTheDocument()
    await user.click(await screen.findByRole('button', { name: 'Importar 1 dia' }))
    expect(await screen.findByText('Venda de 1 dia gravada')).toBeInTheDocument()
  })

  it('planilha do Excel: diz como salvar e não oferece importar', async () => {
    const user = userEvent.setup({ applyAccept: false })
    await render()
    await user.upload(await picker(), new File(['PK\u0003\u0004'], 'venda.xlsx'))
    expect(await screen.findByRole('alert')).toHaveTextContent(/planilha do Excel/)
    expect(screen.queryByRole('button', { name: /^Importar/ })).not.toBeInTheDocument()
  })

  it('sem conferir o que já está gravado, avisa que pode substituir e deixa importar', async () => {
    const user = userEvent.setup()
    await render()
    const field = await picker()
    const spy = spyOnTransport()
    spy.intercept((request) => (request.url.includes('/sales?') ? { status: 500, body: null } : undefined))
    await user.upload(field, csv('16/12/2026;101;Pizza;2;99,80'))
    expect(await screen.findByText('Não deu para conferir o que já está gravado')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Importar 1 dia' }))
    expect(await screen.findByText('Venda de 1 dia gravada')).toBeInTheDocument()
    expect(rows('O que foi gravado')).toEqual([expect.stringMatching(/Substituídototal anterior não conferido → R\$ 99,80$/)])
  })

  it('falha no envio mantém a conferência e mostra o motivo', async () => {
    const user = userEvent.setup()
    await render()
    const field = await picker()
    const spy = spyOnTransport()
    spy.intercept((request) =>
      request.url.includes('/imports') ? { status: 413, body: { detail: 'x', type: 'pos_error', code: 'sales_file_too_large' } } : undefined,
    )
    await user.upload(field, csv('15/12/2026;101;Pizza;1;5'))
    await user.click(await screen.findByRole('button', { name: 'Importar 1 dia' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/passa de 2 MB/)
    await waitFor(() => expect(screen.getByRole('button', { name: 'Importar 1 dia' })).toBeEnabled())
  })

  it('baixa o modelo', async () => {
    const user = userEvent.setup()
    const create = vi.fn(() => 'blob:modelo')
    Object.assign(URL, { createObjectURL: create, revokeObjectURL: vi.fn() })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    await render()
    await user.click(await screen.findByRole('button', { name: 'Baixar modelo' }))
    expect(create).toHaveBeenCalledWith(expect.any(Blob))
    expect(click).toHaveBeenCalledOnce()
  })

  it.each(['hr', 'employee'] as const)('%s: acesso negado', async (role) => {
    await render(role)
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.queryByLabelText(/Escolher arquivo/)).not.toBeInTheDocument()
  })
})
