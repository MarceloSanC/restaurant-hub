import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { IDS, renderPage } from '@/test/render'
import { EmployeesPage } from './EmployeesPage'

const PATH = '/u/:unitId/equipe'
const render = (options: Parameters<typeof renderPage>[1] = {}) =>
  renderPage(<EmployeesPage />, { route: `/u/${IDS.centro}/equipe`, path: PATH, as: 'manager', ...options })

const matchMedia = vi.mocked(window.matchMedia)
const defaultMatchMedia = matchMedia.getMockImplementation()

/** Faz as media queries de largura casarem (viewport de desktop → tabela). */
function setDesktopViewport() {
  matchMedia.mockImplementation(
    (query: string) =>
      ({
        matches: query.includes('min-width'),
        media: query,
        onchange: null,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        addListener: vi.fn(),
        removeListener: vi.fn(),
        dispatchEvent: vi.fn(),
      }) as unknown as MediaQueryList,
  )
}

afterEach(() => {
  if (defaultMatchMedia) matchMedia.mockImplementation(defaultMatchMedia)
})

const cards = () => within(screen.getByRole('list', { name: 'Funcionários' })).getAllByRole('listitem')
const cardOf = (name: string) => {
  const item = screen.getByRole('link', { name }).closest('li')
  if (!item) throw new Error(`cartão de ${name} não encontrado`)
  return item
}

describe('EmployeesPage', () => {
  it('lista os funcionários ativos da unidade em cartões (mobile)', async () => {
    await render()
    expect(await screen.findByRole('link', { name: 'Ana Souza' })).toHaveAttribute(
      'href',
      `/u/${IDS.centro}/equipe/e0000000-0000-4000-8000-000000000001`,
    )
    expect(screen.getByRole('heading', { level: 1, name: 'Equipe' })).toBeInTheDocument()
    expect(cards()).toHaveLength(10)
    expect(screen.getByText('10 funcionários')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Karina Duarte' })).not.toBeInTheDocument() // desligada
    expect(screen.queryByRole('link', { name: 'Larissa Moura' })).not.toBeInTheDocument() // outra unidade

    const ana = within(cardOf('Ana Souza'))
    expect(await ana.findByText('Atendente')).toBeInTheDocument()
    expect(ana.getByText('Caixa')).toBeInTheDocument()
    expect(ana.getByText('44 h')).toBeInTheDocument()
    expect(ana.getByText('Noite')).toBeInTheDocument()
    expect(ana.getByText('Com login')).toBeInTheDocument()
    expect(ana.getByText('Ativo')).toBeInTheDocument()

    const gabriela = within(cardOf('Gabriela Teixeira'))
    expect(gabriela.getByText('Sob demanda')).toBeInTheDocument()
    expect(gabriela.getByText('Sem login')).toBeInTheDocument()
    expect(within(cardOf('Carla Mendes')).getByText('Sem preferência')).toBeInTheDocument()
  })

  it('vira tabela com as colunas da equipe no desktop', async () => {
    setDesktopViewport()
    await render()
    const table = await screen.findByRole('table')
    for (const column of ['Nome', 'Funções', 'Jornada', 'Preferência de turno', 'Login', 'Status']) {
      expect(within(table).getByRole('columnheader', { name: column })).toBeInTheDocument()
    }
    expect(within(table).getAllByRole('row')).toHaveLength(11) // cabeçalho + 10 ativos
    const row = within(table).getByRole('link', { name: 'Henrique Alves' }).closest('tr') as HTMLElement
    expect(await within(row).findByText('Auxiliar de cozinha')).toBeInTheDocument()
    expect(within(row).getByText('22,5 h')).toBeInTheDocument()
    expect(within(row).getByText('Sem preferência')).toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Funcionários' })).not.toBeInTheDocument()
  })

  it('busca por nome ignorando acento e caixa', async () => {
    await render()
    const user = userEvent.setup()
    await user.type(await screen.findByLabelText('Buscar por nome'), 'fabio')
    await waitFor(() => expect(cards()).toHaveLength(1))
    expect(screen.getByRole('link', { name: 'Fábio Nunes' })).toBeInTheDocument()
    expect(screen.getByText('1 de 10 funcionários')).toBeInTheDocument()
  })

  it('filtra por função', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByRole('link', { name: 'Ana Souza' })
    await user.selectOptions(screen.getByLabelText('Função'), await screen.findByRole('option', { name: 'Bartender' }))
    await waitFor(() => expect(cards()).toHaveLength(2))
    expect(screen.getByRole('link', { name: 'Diego Rocha' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Gabriela Teixeira' })).toBeInTheDocument()
  })

  it('mostra os desligados ao ligar o seletor (include_inactive)', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByRole('link', { name: 'Ana Souza' })
    await user.click(screen.getByRole('switch', { name: 'Mostrar desligados' }))
    expect(await screen.findByRole('link', { name: 'Karina Duarte' })).toBeInTheDocument()
    expect(within(cardOf('Karina Duarte')).getByText('Desligado')).toBeInTheDocument()
    expect(cards()).toHaveLength(11)
    expect(screen.getByText('Ativos e desligados')).toBeInTheDocument()
  })

  it('lê os filtros da URL (link compartilhável)', async () => {
    await render({ route: `/u/${IDS.centro}/equipe?q=kar&desligados=1` })
    expect(await screen.findByRole('link', { name: 'Karina Duarte' })).toBeInTheDocument()
    expect(cards()).toHaveLength(1)
    expect(screen.getByLabelText('Buscar por nome')).toHaveValue('kar')
    expect(screen.getByRole('switch', { name: 'Mostrar desligados' })).toBeChecked()
  })

  it('avisa quando nada combina com os filtros e deixa limpar', async () => {
    await render({ route: `/u/${IDS.centro}/equipe?q=zzz` })
    expect(await screen.findByText('Nenhum funcionário encontrado')).toBeInTheDocument()
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Limpar filtros' }))
    await waitFor(() => expect(cards()).toHaveLength(10))
    expect(screen.getByLabelText('Buscar por nome')).toHaveValue('')
  })

  it('convida a cadastrar o primeiro funcionário quando a unidade está vazia', async () => {
    await render({ scenario: 'empty', extraRoutes: [{ path: `${PATH}/novo`, element: <p>Formulário de cadastro</p> }] })
    expect(await screen.findByText('Nenhum funcionário ainda')).toBeInTheDocument()
    const user = userEvent.setup()
    await user.click(screen.getAllByRole('link', { name: 'Novo funcionário' })[0] as HTMLElement)
    expect(await screen.findByText('Formulário de cadastro')).toBeInTheDocument()
  })

  it('mostra acesso negado ao funcionário e esconde o cadastro', async () => {
    await render({ as: 'employee' })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Novo funcionário' })).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Buscar por nome')).not.toBeInTheDocument()
  })

  it('mostra acesso negado ao gerente numa unidade que não é a dele', async () => {
    await render({ route: `/u/${IDS.shopping}/equipe` })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})
