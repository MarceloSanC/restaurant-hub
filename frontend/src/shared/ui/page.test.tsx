import { act, render, screen } from '@testing-library/react'
import { Users } from 'lucide-react'
import { afterEach, describe, expect, it } from 'vitest'
import { Button } from './button'
import { Avatar, initials, Kbd, toast, Toaster, VisuallyHidden } from './misc'
import { Grid, Page, PageHeader, Stat, useDocumentTitle } from './page'

afterEach(() => {
  document.title = ''
})

describe('PageHeader', () => {
  it('define o <title> da aba com o nome do produto e o restaura ao desmontar', () => {
    document.title = 'Restaurant Hub'
    const { unmount } = render(<PageHeader title="Equipe" />)
    expect(document.title).toBe('Equipe · Restaurant Hub')
    unmount()
    expect(document.title).toBe('Restaurant Hub')
  })

  it('acompanha a troca de título', () => {
    const { rerender } = render(<PageHeader title="Equipe" />)
    rerender(<PageHeader title="Escalas" />)
    expect(document.title).toBe('Escalas · Restaurant Hub')
  })

  it('tem um único h1, com descrição, ações e a linha acima do título', () => {
    render(
      <PageHeader
        title="Equipe"
        description="Funcionários desta unidade."
        actions={<Button>Novo funcionário</Button>}
        eyebrow={<span>Centro</span>}
      />,
    )
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    expect(screen.getByRole('heading', { level: 1, name: 'Equipe' })).toBeInTheDocument()
    expect(screen.getByRole('banner')).toHaveTextContent('Funcionários desta unidade.')
    expect(screen.getByRole('button', { name: 'Novo funcionário' })).toBeInTheDocument()
    expect(screen.getByText('Centro')).toBeInTheDocument()
  })

  it('useDocumentTitle serve a telas sem PageHeader', () => {
    function Screen() {
      useDocumentTitle('Entrar')
      return null
    }
    render(<Screen />)
    expect(document.title).toBe('Entrar · Restaurant Hub')
  })
})

describe('Page / Grid', () => {
  it('são contêineres que aceitam classe e atributos', () => {
    render(
      <Page data-testid="page" className="gap-2">
        <Grid data-testid="grid" className="xl:grid-cols-3" />
      </Page>,
    )
    expect(screen.getByTestId('page')).toHaveClass('max-w-7xl', 'gap-2')
    expect(screen.getByTestId('page')).not.toHaveClass('gap-6')
    expect(screen.getByTestId('grid')).toHaveClass('grid', 'xl:grid-cols-3')
  })
})

describe('Stat', () => {
  it('mostra rótulo, valor e dica; o ícone é decorativo', () => {
    render(<Stat label="Funcionários ativos" value="12" hint="2 sob demanda" icon={<Users />} />)
    expect(screen.getByText('Funcionários ativos')).toBeInTheDocument()
    expect(screen.getByText('12')).toHaveClass('tabular', 'text-foreground')
    expect(screen.getByText('2 sob demanda')).toBeInTheDocument()
    expect(document.querySelector('svg')?.parentElement).toHaveAttribute('aria-hidden', 'true')
  })

  it.each([
    ['positive', 'text-positive'],
    ['negative', 'text-negative'],
    ['warning', 'text-warning-text'],
  ] as const)('tom %s colore o valor', (tone, className) => {
    render(<Stat label="Cobertura" value="87%" tone={tone} />)
    expect(screen.getByText('87%')).toHaveClass(className)
  })
})

describe('initials', () => {
  it.each([
    ['Ana Paula Souza', 'AS'],
    ['Ana', 'A'],
    ['  bruno   lima  ', 'BL'],
    ['élcio de sá', 'ÉS'],
    ['dono@bellavista.dev', 'D'],
    ['', '?'],
    ['   ', '?'],
  ])('%j → %s', (name, expected) => {
    expect(initials(name)).toBe(expected)
  })
})

describe('Avatar / VisuallyHidden / Kbd', () => {
  it('Avatar mostra as iniciais já no primeiro render (sem quadro vazio)', () => {
    render(<Avatar name="Ana Souza" className="size-7" />)
    expect(screen.getByText('AS')).toBeInTheDocument()
  })

  it('VisuallyHidden fica só para leitor de tela; Kbd usa <kbd>', () => {
    render(
      <>
        <VisuallyHidden>Carregando</VisuallyHidden>
        <Kbd>Ctrl K</Kbd>
      </>,
    )
    expect(screen.getByText('Carregando')).toHaveClass('sr-only')
    expect(screen.getByText('Ctrl K').tagName).toBe('KBD')
  })
})

describe('Toaster', () => {
  it('exibe o feedback de uma mutação', async () => {
    render(<Toaster theme="light" />)
    act(() => {
      toast.success('Escala publicada')
    })
    expect(await screen.findByText('Escala publicada')).toBeInTheDocument()
  })
})
