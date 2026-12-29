import { render as renderDom, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { ModuleSettings } from '@/shared/api/schema'
import { toast } from '@/shared/ui/misc'
import { spyOnTransport } from '@/test/helpers'
import { getServerDb, installMock, loginAs, Providers, renderPage, setServerModules, type TestAccount } from '@/test/render'
import { MODULES } from '@/entities/modules'
import { ModulesSettingsPage } from './ModulesSettingsPage'

const render = (as: TestAccount = 'owner', modules?: Record<string, boolean>) =>
  renderPage(<ModulesSettingsPage />, { route: '/configuracoes/modulos', path: '/configuracoes/modulos', as, modules, before: () => void (modules ?? (getServerDb().moduleSettings = [])) })

const toggle = (name: string) => screen.findByRole('switch', { name })
const saved = () => apiFetch<ModuleSettings>('/module-settings')

afterEach(() => vi.restoreAllMocks())

describe('ModulesSettingsPage', () => {
  it('lista todos os módulos com disponibilidade, Step e link para os detalhes', async () => {
    await render()
    await toggle('Estoque')
    // Os itens do aviso e do diálogo não contam: só a lista de módulos tem chave.
    expect(screen.getAllByRole('switch')).toHaveLength(MODULES.length)
    const inventory = screen.getByRole('heading', { name: 'Estoque' }).closest('li') as HTMLElement
    expect(within(inventory).getByText('Disponível')).toBeInTheDocument()
    expect(within(inventory).getByText('Step 9')).toBeInTheDocument()
    expect(within(inventory).getByRole('link', { name: /ver detalhes de estoque/i })).toHaveAttribute('href', '/modulos/inventory')
    const delivery = screen.getByRole('heading', { name: 'Delivery' }).closest('li') as HTMLElement
    expect(within(delivery).getByText('Disponível')).toBeInTheDocument()
    expect(screen.queryByText('Planejado')).not.toBeInTheDocument()
    expect(screen.queryByText('Prévia')).not.toBeInTheDocument()
  })

  it('diz a quem vale e que desligar não é controle de acesso', async () => {
    await render()
    expect(await screen.findByText(/Vale para todos do restaurante, em qualquer aparelho/)).toBeInTheDocument()
    expect(screen.getByText(/não é controle de acesso/i)).toBeInTheDocument()
  })

  it('mostra o que está ligado no servidor; a escala não se desliga', async () => {
    await render('owner', { hub: false, delivery: true })
    expect(await toggle('Hub de análise')).not.toBeChecked()
    expect(await toggle('Delivery')).toBeChecked()
    const scheduling = await toggle('Escala')
    expect(scheduling).toBeChecked()
    expect(scheduling).toBeDisabled()
    expect(scheduling).toHaveAccessibleDescription('Sempre ativo')
  })

  it('desliga e religa na hora, gravando no servidor', async () => {
    const done = vi.spyOn(toast, 'success')
    await render()
    const user = userEvent.setup()
    const inventory = await toggle('Estoque')
    await user.click(inventory)
    await waitFor(() => expect(inventory).not.toBeChecked())
    expect(done).toHaveBeenLastCalledWith('Estoque desligado.')
    await expect(saved()).resolves.toMatchObject({ version: 1, modules: { inventory: false, hub: true, scheduling: true } })
    await waitFor(() => expect(inventory).toBeEnabled())
    await user.click(inventory)
    await waitFor(() => expect(inventory).toBeChecked())
    expect(done).toHaveBeenLastCalledWith('Estoque ligado.')
  })

  it('outra pessoa mudou antes: avisa, não grava a desta e mostra como ficou', async () => {
    await render()
    const user = userEvent.setup()
    await toggle('Estoque')
    setServerModules({ hub: false })
    await user.click(await toggle('Delivery'))
    expect(await screen.findByText('Outra pessoa mudou os módulos enquanto você estava aqui')).toBeInTheDocument()
    expect(screen.getByText(/A sua mudança em Delivery não foi gravada/)).toBeInTheDocument()
    expect(await toggle('Hub de análise')).not.toBeChecked()
    expect(await toggle('Delivery')).toBeChecked()
    // Agora sobre a versão nova, entra, e o aviso sai.
    await user.click(await toggle('Delivery'))
    await waitFor(async () => expect(await toggle('Delivery')).not.toBeChecked())
    expect(screen.queryByText('Outra pessoa mudou os módulos enquanto você estava aqui')).not.toBeInTheDocument()
    await expect(saved()).resolves.toMatchObject({ modules: { hub: false, delivery: false } })
  })

  it('outra falha aparece na tela e a chave fica como estava', async () => {
    await render()
    const hub = await toggle('Hub de análise')
    spyOnTransport().intercept((r) => (r.method === 'PUT' ? { status: 500, body: null } : undefined))
    await userEvent.click(hub)
    expect(await screen.findByText(/Hub de análise ficou como estava/)).toHaveAttribute('role', 'alert')
    expect(hub).toBeChecked()
  })

  it('Pedidos em mesa nasce desligado, e ligar pede confirmação do acesso sem login', async () => {
    await render()
    const user = userEvent.setup()
    const tables = await toggle('Pedidos em mesa')
    expect(tables).not.toBeChecked()
    expect(tables).toHaveAccessibleDescription(/sem login pelo QR code/)

    await user.click(tables)
    const dialog = await screen.findByRole('dialog', { name: 'Ligar Pedidos em mesa?' })
    expect(within(dialog).getByText(/Quem tiver o QR code de uma mesa vê o cardápio/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Manter desligado' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    await expect(saved()).resolves.toMatchObject({ version: 0, modules: { ordering: false } })

    await user.click(tables)
    await user.click(await screen.findByRole('button', { name: 'Ligar Pedidos em mesa' }))
    await waitFor(async () => expect(await toggle('Pedidos em mesa')).toBeChecked())
    await expect(saved()).resolves.toMatchObject({ modules: { ordering: true } })

    // Desligar fecha o acesso: não precisa de confirmação.
    await waitFor(async () => expect(await toggle('Pedidos em mesa')).toBeEnabled())
    await user.click(await toggle('Pedidos em mesa'))
    await waitFor(async () => expect(await toggle('Pedidos em mesa')).not.toBeChecked())
  })

  it('sem conseguir ler, mostra o erro em vez de chaves que não valem', async () => {
    installMock()
    await loginAs('owner')
    const spy = spyOnTransport()
    spy.intercept((r) => (r.url.endsWith('/module-settings') ? { status: 500, body: null } : undefined))
    renderDom(
      <Providers>
        <MemoryRouter>
          <ModulesSettingsPage />
        </MemoryRouter>
      </Providers>,
    )
    const retry = await screen.findByRole('button', { name: /tentar (de novo|novamente)/i })
    expect(screen.queryByRole('switch')).not.toBeInTheDocument()
    spy.clearIntercept()
    await userEvent.click(retry)
    expect(await toggle('Estoque')).toBeChecked()
  })

  it.each(['manager', 'hr', 'employee', 'admin'] as const)('nega o acesso ao papel %s', async (account) => {
    await render(account)
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(screen.queryByRole('switch')).not.toBeInTheDocument()
  })
})
