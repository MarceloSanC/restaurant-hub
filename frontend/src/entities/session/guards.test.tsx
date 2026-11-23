import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactElement } from 'react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { installMock, loginAs, Providers, type TestAccount } from '@/test/render'
import { Can, RedirectIfAuthenticated, RequireAuth } from './guards'
import { useSession } from './SessionProvider'

function LocationProbe({ label }: { label: string }) {
  const location = useLocation()
  return (
    <p>
      {label} | {location.pathname}
      {location.search} | {JSON.stringify(location.state)}
    </p>
  )
}

async function renderAt(route: string, routes: ReactElement, as: TestAccount | null) {
  installMock()
  if (as) await loginAs(as)
  render(
    <Providers>
      <MemoryRouter initialEntries={[route]}>
        <Routes>{routes}</Routes>
      </MemoryRouter>
    </Providers>,
  )
}

const ROUTES = (
  <>
    <Route path="/login" element={<RedirectIfAuthenticated><LocationProbe label="login" /></RedirectIfAuthenticated>} />
    <Route path="/" element={<RequireAuth><LocationProbe label="início" /></RequireAuth>} />
    <Route path="/u/:unitId/equipe" element={<RequireAuth><LocationProbe label="equipe" /></RequireAuth>} />
  </>
)

describe('RequireAuth', () => {
  it('anônimo vai para /login guardando o destino (path + query) em state.from', async () => {
    await renderAt('/u/abc/equipe?inativos=1', ROUTES, null)
    expect(screen.getByText('login | /login | {"from":"/u/abc/equipe?inativos=1"}')).toBeInTheDocument()
  })

  it('com sessão renderiza o conteúdo', async () => {
    await renderAt('/u/abc/equipe', ROUTES, 'manager')
    expect(screen.getByText('equipe | /u/abc/equipe | null')).toBeInTheDocument()
  })
})

describe('RedirectIfAuthenticated', () => {
  it('visitante vê a tela pública', async () => {
    await renderAt('/login', ROUTES, null)
    expect(screen.getByText('login | /login | null')).toBeInTheDocument()
  })

  it('com sessão, /login leva ao início', async () => {
    await renderAt('/login', ROUTES, 'owner')
    expect(screen.getByText('início | / | null')).toBeInTheDocument()
  })
})

describe('RedirectIfAuthenticated — destino guardado', () => {
  async function renderLoginWith(state: unknown) {
    installMock()
    await loginAs('manager')
    render(
      <Providers>
        <MemoryRouter initialEntries={[{ pathname: '/login', state }]}>
          <Routes>
            <Route path="/login" element={<RedirectIfAuthenticated><LocationProbe label="login" /></RedirectIfAuthenticated>} />
            <Route path="*" element={<LocationProbe label="destino" />} />
          </Routes>
        </MemoryRouter>
      </Providers>,
    )
  }

  it('com sessão e um destino guardado (state.from), vai para o DESTINO — não para o início', async () => {
    await renderLoginWith({ from: '/u/abc/equipe?inativos=1' })
    expect(screen.getByText(/^destino \| \/u\/abc\/equipe\?inativos=1 \|/)).toBeInTheDocument()
  })

  it.each([
    ['URL absoluta', { from: 'https://exemplo.com/roubo' }],
    ['protocol-relative', { from: '//exemplo.com/roubo' }],
    ['não é texto', { from: { pathname: '/x' } }],
    ['vazio', { from: '' }],
    ['state sem from', { outro: 1 }],
  ])('destino que não é um path interno (%s) é ignorado: vai para o início', async (_, state) => {
    await renderLoginWith(state)
    expect(screen.getByText(/^destino \| \/ \|/)).toBeInTheDocument()
  })
})

describe('RequireAuth — saída explícita', () => {
  function LogoutButton() {
    const { logout } = useSession()
    return (
      <button type="button" onClick={() => void logout()}>
        Sair
      </button>
    )
  }

  it('depois de "Sair", o login NÃO guarda a página de quem saiu (a próxima pessoa começa do início)', async () => {
    installMock()
    await loginAs('manager')
    render(
      <Providers>
        <MemoryRouter initialEntries={['/u/abc/equipe/funcionario-7']}>
          <Routes>
            <Route path="/login" element={<LocationProbe label="login" />} />
            <Route path="*" element={<RequireAuth><LogoutButton /></RequireAuth>} />
          </Routes>
        </MemoryRouter>
      </Providers>,
    )
    await userEvent.setup().click(screen.getByRole('button', { name: 'Sair' }))
    expect(await screen.findByText('login | /login | null')).toBeInTheDocument()
  })

  it('sessão que CAI sozinha (refresh recusado) continua guardando o destino para depois do novo login', async () => {
    installMock()
    await loginAs('manager')
    render(
      <Providers>
        <MemoryRouter initialEntries={['/u/abc/equipe']}>
          <Routes>
            <Route path="/login" element={<LocationProbe label="login" />} />
            <Route path="*" element={<RequireAuth><LocationProbe label="equipe" /></RequireAuth>} />
          </Routes>
        </MemoryRouter>
      </Providers>,
    )
    // Outra aba encerrou a sessão (ou o storage foi limpo): não foi um "Sair" desta aba.
    act(() => {
      window.localStorage.removeItem('rh:session')
      window.dispatchEvent(new StorageEvent('storage', { key: 'rh:session' }))
    })
    expect(await screen.findByText('login | /login | {"from":"/u/abc/equipe"}')).toBeInTheDocument()
  })

  it('entrar de novo zera a marca de saída: uma queda posterior volta a guardar o destino', async () => {
    installMock()
    function Controls() {
      const { login, logout, status } = useSession()
      return (
        <>
          <button type="button" onClick={() => void logout()}>
            Sair
          </button>
          <button type="button" onClick={() => void login('gerente@bellavista.dev', 'demo1234')}>
            Entrar
          </button>
          <span>{status}</span>
        </>
      )
    }
    await loginAs('manager')
    render(
      <Providers>
        <Controls />
        <MemoryRouter initialEntries={['/funcoes']}>
          <Routes>
            <Route path="/login" element={<LocationProbe label="login" />} />
            <Route path="*" element={<RequireAuth><LocationProbe label="funções" /></RequireAuth>} />
          </Routes>
        </MemoryRouter>
      </Providers>,
    )
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Sair' }))
    expect(await screen.findByText('login | /login | null')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByText('authenticated')).toBeInTheDocument()
  })
})

describe('Can', () => {
  async function renderCan(ui: ReactElement, as: TestAccount | null) {
    installMock()
    if (as) await loginAs(as)
    render(<Providers>{ui}</Providers>)
  }

  it('mostra o conteúdo quando o papel tem a permissão', async () => {
    await renderCan(<Can permission="manage_staff">Novo funcionário</Can>, 'hr')
    expect(screen.getByText('Novo funcionário')).toBeInTheDocument()
  })

  it('esconde (ou mostra o fallback) quando não tem', async () => {
    await renderCan(
      <>
        <Can permission="manage_schedule">Editar escala</Can>
        <Can permission="manage_schedule" fallback="Somente leitura">
          Publicar
        </Can>
      </>,
      'hr',
    )
    expect(screen.queryByText('Editar escala')).toBeNull()
    expect(screen.queryByText('Publicar')).toBeNull()
    expect(screen.getByText('Somente leitura')).toBeInTheDocument()
  })

  it('filtra por lista de papéis', async () => {
    await renderCan(
      <>
        <Can roles={['owner']}>Só dono</Can>
        <Can roles={['owner', 'manager']}>Dono ou gerente</Can>
      </>,
      'manager',
    )
    expect(screen.queryByText('Só dono')).toBeNull()
    expect(screen.getByText('Dono ou gerente')).toBeInTheDocument()
  })

  it('permissão E papel precisam valer juntos', async () => {
    await renderCan(
      <>
        <Can permission="manage_staff" roles={['owner']}>
          A
        </Can>
        <Can permission="manage_staff" roles={['manager']}>
          B
        </Can>
        <Can permission="manage_tenant" roles={['manager']}>
          C
        </Can>
      </>,
      'manager',
    )
    expect(screen.queryByText('A')).toBeNull()
    expect(screen.getByText('B')).toBeInTheDocument()
    expect(screen.queryByText('C')).toBeNull()
  })

  it('anônimo não vê nada condicionado a papel ou permissão', async () => {
    await renderCan(
      <>
        <Can permission="view_own_schedule">P</Can>
        <Can roles={['employee']}>R</Can>
        <Can>Sem condição</Can>
      </>,
      null,
    )
    expect(screen.queryByText('P')).toBeNull()
    expect(screen.queryByText('R')).toBeNull()
    expect(screen.getByText('Sem condição')).toBeInTheDocument()
  })
})
