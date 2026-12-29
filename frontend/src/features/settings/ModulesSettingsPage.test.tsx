import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { ModuleSettings } from '@/shared/api/schema'
import { toast } from '@/shared/ui/misc'
import { spyOnTransport } from '@/test/helpers'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { MODULES } from '@/entities/modules'
import { ModulesSettingsPage } from './ModulesSettingsPage'

const PREFERENCES_KEY = `rh:modules:${IDS.restaurant}`

const render = (as: TestAccount = 'owner') =>
  renderPage(<ModulesSettingsPage />, { route: '/configuracoes/modulos', path: '/configuracoes/modulos', as })

describe('ModulesSettingsPage', () => {
  it('lista todos os módulos com disponibilidade, Step e link para os detalhes', async () => {
    await render()
    const items = await screen.findAllByRole('listitem')
    expect(items).toHaveLength(MODULES.length)
    const inventory = screen.getByRole('heading', { name: 'Estoque' }).closest('li') as HTMLElement
    expect(within(inventory).getByText('Disponível')).toBeInTheDocument()
    expect(within(inventory).getByText('Step 9')).toBeInTheDocument()
    expect(within(inventory).getByRole('link', { name: /ver detalhes de estoque/i })).toHaveAttribute('href', '/modulos/inventory')
    const timeclock = screen.getByRole('heading', { name: 'Ponto' }).closest('li') as HTMLElement
    expect(within(timeclock).getByText('Prévia')).toBeInTheDocument()
  })

  it('explica o que vale para o restaurante, o que é só deste navegador e que esconder não é controle de acesso', async () => {
    await render()
    expect(await screen.findByText(/os outros são uma preferência deste navegador/i)).toBeInTheDocument()
    expect(screen.getByText(/não é controle de acesso/i)).toBeInTheDocument()
  })

  it('mantém a escala sempre ativa e liga/desliga um módulo opcional na hora', async () => {
    await render()
    const user = userEvent.setup()
    const scheduling = await screen.findByRole('switch', { name: 'Escala' })
    expect(scheduling).toBeChecked()
    expect(scheduling).toBeDisabled()
    expect(screen.getByText('Sempre ativo')).toBeInTheDocument()

    const inventory = screen.getByRole('switch', { name: 'Estoque' })
    expect(inventory).toBeChecked()
    await user.click(inventory)
    expect(inventory).not.toBeChecked()
    expect(JSON.parse(window.localStorage.getItem(PREFERENCES_KEY) ?? '{}')).toMatchObject({ inventory: false, scheduling: true })

    // Religa (a preferência fica em cache de módulo: o teste devolve o estado inicial).
    await user.click(inventory)
    expect(inventory).toBeChecked()
    expect(JSON.parse(window.localStorage.getItem(PREFERENCES_KEY) ?? '{}')).toMatchObject({ inventory: true })
  })

  describe('Pedidos em mesa: vale para o restaurante, no servidor', () => {
    const toggle = () => screen.getByRole('switch', { name: 'Pedidos em mesa' })
    const ready = () => waitFor(() => expect(toggle()).toBeEnabled())

    it('desliga e religa gravando a escolha inteira sob a versão lida', async () => {
      await render()
      await ready()
      expect(toggle()).toBeChecked()
      expect(toggle()).toHaveAccessibleDescription(/pedir sem login/)
      await userEvent.click(toggle())
      await waitFor(() => expect(toggle()).not.toBeChecked())
      const saved = await apiFetch<ModuleSettings>('/module-settings')
      expect(saved).toMatchObject({ version: 2, modules: { ordering: false, hub: true, scheduling: true } })
      await ready()
      await userEvent.click(toggle())
      await waitFor(() => expect(toggle()).toBeChecked())
    })

    it('recusa: avisa e a chave fica como o servidor diz', async () => {
      await render()
      await ready()
      const spy = spyOnTransport()
      spy.intercept((r) => (r.method === 'PUT' ? { status: 409, body: { detail: 'mudou', type: 'identity_error' } } : undefined))
      const warn = vi.spyOn(toast, 'error')
      await userEvent.click(toggle())
      await waitFor(() => expect(warn).toHaveBeenCalledWith('Outra pessoa mudou os módulos agora mesmo. Tente de novo.'))
      expect(toggle()).toBeChecked()
    })
  })

  it.each(['manager', 'hr', 'employee', 'admin'] as const)('nega o acesso ao papel %s', async (account) => {
    await render(account)
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(screen.queryByRole('switch')).not.toBeInTheDocument()
  })
})
