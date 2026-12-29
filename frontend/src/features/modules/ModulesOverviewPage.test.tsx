import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { MODULES, setModuleEnabled } from '@/entities/modules'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { MODULE_DETAILS } from './content'
import { ModulesOverviewPage } from './ModulesOverviewPage'

const renderOverview = (as: TestAccount = 'owner') =>
  renderPage(<ModulesOverviewPage />, { route: '/modulos', path: '/modulos', as })

const group = (name: string) => screen.getByRole('region', { name })

afterEach(() => {
  // A preferência fica num cache de módulo: devolve o padrão para o próximo teste.
  setModuleEnabled(IDS.restaurant, 'hub', true)
})

describe('ModulesOverviewPage', () => {
  it('agrupa todos os módulos por disponibilidade, com Step e link para os detalhes', async () => {
    await renderOverview()
    expect(screen.getByRole('heading', { level: 1, name: 'Módulos' })).toBeInTheDocument()

    const preview = group('Prévia')
    expect(within(preview).getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual(['Ponto', 'Hub de análise'])
    const planned = group('Planejado')
    expect(within(planned).getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual([
      'Caixa (Eyemobile)',
      'Delivery',
      'Assinatura',
    ])
    // A escala é real desde a Stage 4.5 do backend; o estoque, desde as 9.1 e 9.2; mesas e cozinha, desde as 11.1 e 11.2.
    expect(within(group('Disponível')).getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual(['Escala', 'Estoque', 'Pedidos em mesa'])

    expect(screen.getAllByRole('listitem')).toHaveLength(MODULES.length)
    expect(within(planned).getByText('Step 10')).toBeInTheDocument()
    expect(within(preview).getByText('Step 7')).toBeInTheDocument()
    expect(within(preview).getAllByText('Prévia', { selector: 'span' })).toHaveLength(2)
    expect(screen.getByRole('link', { name: 'Ver detalhes de Estoque' })).toHaveAttribute('href', '/modulos/inventory')
    expect(screen.getByRole('link', { name: 'Ver detalhes de Hub de análise' })).toHaveAttribute('href', '/modulos/hub')
    await waitFor(() => expect(screen.getAllByText('Ativo neste restaurante')).toHaveLength(MODULES.length))
  })

  it('o dono tem o atalho para gerenciar e vê o módulo que ocultou', async () => {
    setModuleEnabled(IDS.restaurant, 'hub', false)
    await renderOverview()
    expect(screen.getByRole('link', { name: 'Gerenciar módulos' })).toHaveAttribute('href', '/configuracoes/modulos')
    const hub = screen.getByRole('heading', { level: 3, name: 'Hub de análise' }).closest('li')
    if (!hub) throw new Error('cartão do hub ausente')
    expect(within(hub).getByText('Oculto neste restaurante')).toBeInTheDocument()
    await waitFor(() => expect(screen.getAllByText('Ativo neste restaurante')).toHaveLength(MODULES.length - 1))
  })

  it('quem não é dono vê o roteiro, mas não o atalho de gerenciar', async () => {
    await renderOverview('manager')
    expect(screen.queryByRole('link', { name: 'Gerenciar módulos' })).not.toBeInTheDocument()
    expect(screen.getByText(/é uma escolha do dono do restaurante/)).toBeInTheDocument()
    expect(screen.getAllByRole('listitem')).toHaveLength(MODULES.length)
  })

  it('admin da plataforma não tem restaurante: sem selo de ativo nem aviso do dono', async () => {
    await renderOverview('admin')
    expect(screen.getAllByRole('listitem')).toHaveLength(MODULES.length)
    expect(screen.queryByText('Ativo neste restaurante')).not.toBeInTheDocument()
    expect(screen.queryByText(/é uma escolha do dono/)).not.toBeInTheDocument()
  })
})

describe('conteúdo dos módulos', () => {
  it('todo módulo do catálogo tem texto próprio; os planejados dizem por que ainda não foram decompostos', () => {
    for (const module of MODULES) {
      const details = MODULE_DETAILS[module.id]
      expect(details.summary.length).toBeGreaterThan(40)
      expect(details.businessResult).not.toBe('')
      if (module.availability === 'planned') {
        expect(details.pendingReason).toBeTruthy()
        expect(details.stages).toBeUndefined()
        expect(details.links).toEqual([])
      } else {
        expect(details.stages).toBeTruthy()
        expect(details.links.length).toBeGreaterThan(0)
      }
      for (const dependency of details.dependencies) {
        if (dependency.moduleId) expect(MODULES.some((m) => m.id === dependency.moduleId)).toBe(true)
      }
    }
  })
})
