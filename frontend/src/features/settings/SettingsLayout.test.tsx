import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Building2, Palette, Users } from 'lucide-react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { installMock, loginAs, Providers, type TestAccount } from '@/test/render'
import { SettingsLayout, type SettingsSection } from './SettingsLayout'

const SECTIONS: SettingsSection[] = [
  { path: 'unidades', label: 'Restaurante e unidades', icon: Building2, element: <p>Conteúdo de unidades</p>, permission: 'manage_tenant', group: 'Restaurante' },
  { path: 'usuarios', label: 'Usuários e acessos', icon: Users, element: <p>Conteúdo de usuários</p>, permission: 'manage_users', group: 'Restaurante', badge: 'Prévia' },
  { path: 'aparencia', label: 'Aparência', icon: Palette, element: <p>Conteúdo de aparência</p>, group: 'Pessoal' },
]

async function renderLayout(as: TestAccount) {
  installMock()
  await loginAs(as)
  return render(
    <Providers>
      <MemoryRouter initialEntries={['/configuracoes/aparencia']}>
        <Routes>
          <Route path="/configuracoes" element={<SettingsLayout sections={SECTIONS} />}>
            {SECTIONS.map((section) => (
              <Route key={section.path} path={section.path} element={section.element} />
            ))}
          </Route>
        </Routes>
      </MemoryRouter>
    </Providers>,
  )
}

const sectionLinks = () => screen.getAllByRole('link').map((link) => link.textContent)

describe('SettingsLayout', () => {
  it('dono vê todas as seções, agrupadas, e navega entre elas', async () => {
    await renderLayout('owner')
    const user = userEvent.setup()
    expect(screen.getByRole('heading', { level: 1, name: 'Configurações' })).toBeInTheDocument()
    expect(sectionLinks()).toEqual(['Restaurante e unidades', 'Usuários e acessosPrévia', 'Aparência'])
    expect(screen.getByText('Conteúdo de aparência')).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: /restaurante e unidades/i }))
    expect(await screen.findByText('Conteúdo de unidades')).toBeInTheDocument()
  })

  it('gerente não vê a seção de unidades (manage_tenant), mas vê usuários', async () => {
    await renderLayout('manager')
    expect(sectionLinks()).toEqual(['Usuários e acessosPrévia', 'Aparência'])
  })

  it('funcionário só vê as seções pessoais', async () => {
    await renderLayout('employee')
    expect(sectionLinks()).toEqual(['Aparência'])
    expect(screen.queryByText('Restaurante')).not.toBeInTheDocument()
  })
})
