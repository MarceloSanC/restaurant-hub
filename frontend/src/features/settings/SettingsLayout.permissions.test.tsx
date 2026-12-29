import { render, screen, within } from '@testing-library/react'
import { Blocks, Palette, UserRound, Users } from 'lucide-react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it } from 'vitest'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { installMock, loginAs, Providers, setServerModules, type TestAccount } from '@/test/render'
import { SettingsLayout, type SettingsSection } from './SettingsLayout'

const SECTIONS: SettingsSection[] = [
  { path: 'unidades', label: 'Restaurante e unidades', icon: Blocks, element: <p>Tela de unidades</p>, permission: 'manage_tenant', group: 'Restaurante' },
  { path: 'usuarios', label: 'Usuários e acessos', icon: Users, element: <p>Tela de usuários</p>, permission: 'manage_users', group: 'Restaurante' },
  { path: 'escala', label: 'Escala e validações', icon: Blocks, element: <p>Tela de escala</p>, permission: 'view_schedule', group: 'Restaurante', badge: 'Prévia' },
  { path: 'ponto', label: 'Ponto', icon: Blocks, element: <p>Tela de ponto</p>, permission: 'manage_schedule_settings', group: 'Restaurante' },
  { path: 'eyemobile', label: 'Eyemobile', icon: Blocks, element: <p>Tela do Eyemobile</p>, permission: 'manage_pos_connection', module: 'pos', group: 'Restaurante' },
  { path: 'aparencia', label: 'Aparência', icon: Palette, element: <p>Tela de aparência</p>, group: 'Pessoal' },
  { path: 'conta', label: 'Minha conta', icon: UserRound, element: <p>Tela de conta</p>, group: 'Pessoal' },
]

async function renderSettings(as: TestAccount, route = '/configuracoes/aparencia', modules: Record<string, boolean> = {}) {
  installMock()
  setServerModules(modules)
  await loginAs(as)
  render(
    <Providers>
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route path="/configuracoes" element={<SettingsLayout sections={SECTIONS} />}>
            {SECTIONS.map((s) => (
              <Route key={s.path} path={s.path} element={s.element} />
            ))}
          </Route>
        </Routes>
      </MemoryRouter>
    </Providers>,
  )
}

const sectionNav = () => screen.getByRole('navigation', { name: 'Seções de configuração' })
const sectionLabels = () =>
  within(sectionNav())
    .getAllByRole('link')
    .map((link) => link.textContent)

afterEach(() => {
  setTransport(fetchTransport)
})

describe('SettingsLayout — seções por permissão', () => {
  it('dono vê tudo', async () => {
    await renderSettings('owner')
    await screen.findByRole('link', { name: 'Eyemobile' })
    expect(sectionLabels()).toEqual(['Restaurante e unidades', 'Usuários e acessos', 'Escala e validaçõesPrévia', 'Ponto', 'Eyemobile', 'Aparência', 'Minha conta'])
  })

  it('módulo desligado: a seção dele some do menu', async () => {
    await renderSettings('owner', undefined, { pos: false })
    expect(await screen.findByRole('link', { name: 'Ponto' })).toBeInTheDocument()
    expect(sectionLabels()).not.toContain('Eyemobile')
  })

  it('gerente: usuários e escala, sem unidades nem ponto (só do dono)', async () => {
    await renderSettings('manager')
    expect(sectionLabels()).toEqual(['Usuários e acessos', 'Escala e validaçõesPrévia', 'Aparência', 'Minha conta'])
  })

  it('RH: o mesmo que o gerente', async () => {
    await renderSettings('hr')
    expect(sectionLabels()).toEqual(['Usuários e acessos', 'Escala e validaçõesPrévia', 'Aparência', 'Minha conta'])
  })

  it.each(['employee', 'admin'] as const)('%s: só as seções pessoais — o grupo "Restaurante" nem aparece', async (account) => {
    await renderSettings(account)
    expect(sectionLabels()).toEqual(['Aparência', 'Minha conta'])
    expect(within(sectionNav()).queryByText('Restaurante')).toBeNull()
    expect(within(sectionNav()).getByText('Pessoal')).toBeInTheDocument()
  })
})

describe('SettingsLayout — estrutura', () => {
  it('cabeçalho da página, grupos nomeados e a seção ativa marcada', async () => {
    await renderSettings('owner', '/configuracoes/usuarios')
    expect(screen.getByRole('heading', { level: 1, name: 'Configurações' })).toBeInTheDocument()
    // O <title> é da SEÇÃO, não do layout (o efeito do pai sobrescreveria o do filho).
    expect(document.title).not.toBe('Configurações · Restaurant Hub')
    expect(within(sectionNav()).getByText('Restaurante')).toBeInTheDocument()
    expect(within(sectionNav()).getByText('Pessoal')).toBeInTheDocument()
    expect(within(sectionNav()).getByRole('link', { name: 'Usuários e acessos' })).toHaveAttribute('aria-current', 'page')
    expect(within(sectionNav()).getByRole('link', { name: 'Aparência' })).not.toHaveAttribute('aria-current')
  })

  it('os links são relativos a /configuracoes e a seção da rota é renderizada', async () => {
    await renderSettings('owner', '/configuracoes/conta')
    expect(within(sectionNav()).getByRole('link', { name: 'Minha conta' })).toHaveAttribute('href', '/configuracoes/conta')
    expect(within(sectionNav()).getByRole('link', { name: /Escala e validações/ })).toHaveAttribute('href', '/configuracoes/escala')
    expect(screen.getByText('Tela de conta')).toBeInTheDocument()
    expect(screen.queryByText('Tela de aparência')).toBeNull()
  })

  it('esconder não é proteger: a URL direta de uma seção oculta ainda renderiza a tela (o servidor é quem nega)', async () => {
    await renderSettings('employee', '/configuracoes/usuarios')
    expect(screen.getByText('Tela de usuários')).toBeInTheDocument()
    expect(within(sectionNav()).queryByRole('link', { name: 'Usuários e acessos' })).toBeNull()
  })
})
