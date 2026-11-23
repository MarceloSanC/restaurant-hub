import { screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { renderPage } from '@/test/render'
import { MySchedulePage } from './MySchedulePage'

// Modo `live` (backend real): "minha escala" é rota PREVISTA — o cliente nem chama a rede.
vi.mock('@/shared/config/env', () => ({ env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined } }))

describe('minha escala no modo live (rota prevista sem backend)', () => {
  it.each(['employee', 'manager'] as const)('%s vê "Recurso em desenvolvimento" com a Stage que a entrega', async (account) => {
    await renderPage(<MySchedulePage />, { route: '/minha-escala', path: '/minha-escala', as: account })
    const state = await screen.findByRole('status')
    expect(state).toHaveTextContent('Recurso em desenvolvimento')
    expect(state).toHaveTextContent('O backend ainda não oferece a consulta da própria escala')
    expect(state).toHaveTextContent('Stage 4.5')
    expect(screen.queryByText('Prévia com dados de demonstração')).not.toBeInTheDocument()
    // A navegação de semana continua disponível (não depende do dado).
    expect(screen.getByRole('button', { name: 'Próxima semana' })).toBeInTheDocument()
  })
})
