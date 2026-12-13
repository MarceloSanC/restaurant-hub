import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { renderPage, TEST_ACCOUNTS } from '@/test/render'
import { LoginPage } from './LoginPage'

describe('LoginPage', () => {
  it('entra com credenciais válidas e vai para o destino', async () => {
    await renderPage(<LoginPage />, {
      route: '/login',
      path: '/login',
      as: null,
      extraRoutes: [{ path: '/', element: <p>Área logada</p> }],
    })
    const user = userEvent.setup()
    await user.type(screen.getByLabelText(/e-mail/i), TEST_ACCOUNTS.manager)
    await user.type(screen.getByLabelText(/senha/i), 'demo1234')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByText('Área logada')).toBeInTheDocument()
    expect(window.localStorage.getItem('rh:session')).toContain('accessToken')
  })

  it('mostra erro acionável para senha errada (401) sem revelar qual campo', async () => {
    await renderPage(<LoginPage />, { route: '/login', path: '/login', as: null })
    const user = userEvent.setup()
    await user.type(screen.getByLabelText(/e-mail/i), TEST_ACCOUNTS.owner)
    await user.type(screen.getByLabelText(/senha/i), 'errada123')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByText(/e-mail ou senha incorretos/i)).toBeInTheDocument()
  })

  it('valida e-mail no cliente antes de chamar o servidor', async () => {
    await renderPage(<LoginPage />, { route: '/login', path: '/login', as: null })
    const user = userEvent.setup()
    await user.type(screen.getByLabelText(/e-mail/i), 'sem-arroba')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))
    await waitFor(() => expect(screen.getByText(/informe um e-mail válido/i)).toBeInTheDocument())
  })
})
