import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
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

  it('explica que é preferência do navegador e que esconder não é controle de acesso', async () => {
    await render()
    expect(await screen.findByText(/preferência deste navegador, para este restaurante/i)).toBeInTheDocument()
    expect(screen.getByText(/não é controle de acesso/i)).toBeInTheDocument()
    expect(screen.getByText(/a configuração de módulos por restaurante ainda não existe na api/i)).toBeInTheDocument()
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

  it.each(['manager', 'hr', 'employee', 'admin'] as const)('nega o acesso ao papel %s', async (account) => {
    await render(account)
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(screen.queryByRole('switch')).not.toBeInTheDocument()
  })
})
