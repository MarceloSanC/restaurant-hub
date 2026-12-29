import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { CalendarX } from 'lucide-react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, plannedObject, type PlannedRef } from '@/shared/api/errors'
import { PLANNED } from '@/shared/api/planned'

const envState = vi.hoisted(() => ({ apiBaseUrl: 'http://api.test', apiMode: 'mock' as 'mock' | 'live', mockScenario: undefined }))
vi.mock('@/shared/config/env', () => ({ env: envState }))

import { Badge, badgeVariants } from './badge'
import { Button } from './button'
import { Callout, PreviewBadge, PreviewNotice } from './callout'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from './card'
import { NotFoundPage } from './not-found-page'
import { PageSkeleton, Skeleton } from './skeleton'
import { EmptyState, ErrorState, NotAvailableState } from './states'
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from './table'

/** Uma rota prevista com Stage. Nenhuma do registro tem hoje; o texto delas continua valendo para a próxima. */
const WITH_STAGE: PlannedRef = { stage: '8.2', title: 'Os painéis do hub de análise' }

beforeEach(() => {
  envState.apiMode = 'mock'
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('ErrorState', () => {
  it('erro genérico: alerta com a mensagem e botão de tentar de novo', async () => {
    const onRetry = vi.fn()
    render(<ErrorState error={new ApiError({ status: 0, type: 'network' })} onRetry={onRetry} />)
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('Não foi possível carregar')
    expect(alert).toHaveTextContent('Não foi possível conectar à API.')
    await userEvent.setup().click(screen.getByRole('button', { name: 'Tentar novamente' }))
    expect(onRetry).toHaveBeenCalledTimes(1)
  })

  it('sem onRetry não oferece o botão', () => {
    render(<ErrorState error={new Error('Falhou')} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Falhou')
    expect(screen.queryByRole('button')).toBeNull()
  })

  it('mostra o detail de domínio do servidor', () => {
    render(<ErrorState error={new ApiError({ status: 404, type: 'staff_error', detail: "funcionário não encontrado: 'e1'" })} />)
    expect(screen.getByRole('alert')).toHaveTextContent("Funcionário não encontrado: 'e1'")
  })

  it('valor lançado que não é Error cai na mensagem padrão', () => {
    render(<ErrorState error="quebrou" />)
    expect(screen.getByRole('alert')).toHaveTextContent('Não foi possível carregar.')
  })

  it('restaurante que só consulta: diz isso, não "Acesso negado"', () => {
    const payload = { type: 'billing_error', code: 'subscription_read_only' }
    render(<ErrorState error={new ApiError({ status: 403, type: 'billing_error', payload })} />)
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('O restaurante só pode consultar')
    expect(alert).toHaveTextContent('Configurações › Assinatura')
    expect(alert).not.toHaveTextContent('Acesso negado')
  })

  it('403: "Acesso negado", sem retry (repetir não resolve)', () => {
    render(<ErrorState error={new ApiError({ status: 403, type: 'forbidden', detail: 'acesso negado' })} onRetry={vi.fn()} />)
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('Acesso negado')
    expect(alert).toHaveTextContent(/peça acesso ao dono/i)
    expect(screen.queryByRole('button', { name: 'Tentar novamente' })).toBeNull()
  })

  it('not_available: estado "em desenvolvimento" com a Stage, como status (não alerta)', () => {
    render(<ErrorState error={new ApiError({ status: 501, type: 'not_available', planned: WITH_STAGE })} onRetry={vi.fn()} />)
    const status = screen.getByRole('status')
    expect(status).toHaveTextContent('Recurso em desenvolvimento')
    expect(status).toHaveTextContent(plannedObject(WITH_STAGE))
    expect(status).toHaveTextContent('Stage 8.2')
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.queryByRole('button')).toBeNull()
  })
})

describe('NotAvailableState', () => {
  it('lacuna sem Stage', () => {
    render(<NotAvailableState planned={PLANNED.scheduleChanges} />)
    expect(screen.getByRole('status')).toHaveTextContent(/o pedido está registrado como lacuna da API/)
    expect(screen.getByRole('status')).toHaveTextContent('VITE_USE_MOCK=true')
  })

  it('sem referência usa um texto genérico', () => {
    render(<NotAvailableState />)
    expect(screen.getByRole('status')).toHaveTextContent(/O backend ainda não oferece/)
  })
})

describe('EmptyState', () => {
  it('título, texto e a ação que resolve — sem papel de alerta', () => {
    render(
      <EmptyState icon={CalendarX} title="Nenhum funcionário ainda" action={<Button>Novo funcionário</Button>}>
        Cadastre o primeiro para montar a escala.
      </EmptyState>,
    )
    expect(screen.getByText('Nenhum funcionário ainda')).toBeInTheDocument()
    expect(screen.getByText('Cadastre o primeiro para montar a escala.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Novo funcionário' })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.queryByRole('status')).toBeNull()
  })

  it('só o título também vale', () => {
    render(<EmptyState title="Nada por aqui" />)
    expect(screen.getByText('Nada por aqui')).toBeInTheDocument()
  })
})

describe('Callout', () => {
  it('é uma nota por default e um alerta quando negativo', () => {
    render(
      <>
        <Callout title="Dica">Texto informativo</Callout>
        <Callout tone="negative" title="Erro">
          Algo falhou
        </Callout>
      </>,
    )
    expect(screen.getByRole('note')).toHaveTextContent('DicaTexto informativo')
    expect(screen.getByRole('alert')).toHaveTextContent('ErroAlgo falhou')
  })

  it.each(['info', 'positive', 'warning'] as const)('tom %s é nota com ícone decorativo', (tone) => {
    render(<Callout tone={tone} title="Título" action={<Button>Ação</Button>} />)
    const note = screen.getByRole('note')
    expect(note.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
    expect(screen.getByRole('button', { name: 'Ação' })).toBeInTheDocument()
  })
})

describe('PreviewNotice / PreviewBadge', () => {
  it('modo mock: avisa que é prévia e cita a Stage', () => {
    render(<PreviewNotice planned={WITH_STAGE} />)
    const note = screen.getByRole('note')
    expect(note).toHaveTextContent('Prévia com dados de demonstração')
    expect(note).toHaveTextContent('O backend ainda não oferece os painéis do hub de análise (chega com a Stage 8.2)')
    expect(note).toHaveTextContent(/nada aqui é gravado no servidor real/)
  })

  it('modo mock: lacuna sem Stage', () => {
    render(<PreviewNotice planned={PLANNED.scheduleChanges} />)
    expect(screen.getByRole('note')).toHaveTextContent('(lacuna registrada para o backend)')
  })

  it('modo live: não renderiza nada (a tela cai em NotAvailableState)', () => {
    envState.apiMode = 'live'
    const { container } = render(<PreviewNotice planned={WITH_STAGE} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('PreviewBadge mostra a Stage quando há e "Lacuna da API" no title quando não', () => {
    const { rerender } = render(<PreviewBadge planned={WITH_STAGE} />)
    expect(screen.getByText('Prévia · Stage 8.2')).toHaveAttribute('title', 'Depende da Stage 8.2 do backend')
    rerender(<PreviewBadge planned={PLANNED.scheduleChanges} />)
    expect(screen.getByText('Prévia')).toHaveAttribute('title', 'Lacuna da API')
  })
})

describe('Table', () => {
  it('expõe a semântica de tabela, com cabeçalhos de coluna e legenda', () => {
    render(
      <Table>
        <TableCaption>Equipe do Centro</TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead>Nome</TableHead>
            <TableHead>Jornada</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow>
            <TableCell>Ana Souza</TableCell>
            <TableCell>44 h</TableCell>
          </TableRow>
        </TableBody>
      </Table>,
    )
    const table = screen.getByRole('table', { name: 'Equipe do Centro' })
    expect(table.parentElement).toHaveClass('overflow-x-auto')
    const headers = screen.getAllByRole('columnheader')
    expect(headers.map((h) => h.textContent)).toEqual(['Nome', 'Jornada'])
    for (const header of headers) expect(header).toHaveAttribute('scope', 'col')
    expect(screen.getAllByRole('row')).toHaveLength(2)
    expect(screen.getByRole('cell', { name: 'Ana Souza' })).toBeInTheDocument()
  })
})

describe('Badge / Card / Skeleton', () => {
  it('Badge aplica a variante e aceita atributos', () => {
    render(
      <>
        <Badge>Neutro</Badge>
        <Badge variant="positive" title="No ar">
          Ativo
        </Badge>
      </>,
    )
    expect(screen.getByText('Neutro')).toHaveClass('bg-muted')
    expect(screen.getByText('Ativo')).toHaveClass('text-positive')
    expect(screen.getByText('Ativo')).toHaveAttribute('title', 'No ar')
    for (const variant of ['neutral', 'accent', 'positive', 'negative', 'warning', 'info', 'outline'] as const) {
      expect(badgeVariants({ variant })).toContain('rounded-full')
    }
  })

  it('Card é uma seção com título h2 e partes', () => {
    render(
      <Card aria-label="Jornada">
        <CardHeader>
          <CardTitle>Jornada</CardTitle>
          <CardDescription>Horas por semana</CardDescription>
        </CardHeader>
        <CardContent>Conteúdo</CardContent>
        <CardFooter>Rodapé</CardFooter>
      </Card>,
    )
    expect(screen.getByRole('region', { name: 'Jornada' })).toHaveTextContent('Conteúdo')
    expect(screen.getByRole('heading', { level: 2, name: 'Jornada' })).toBeInTheDocument()
    expect(screen.getByText('Horas por semana')).toBeInTheDocument()
    expect(screen.getByText('Rodapé')).toBeInTheDocument()
  })

  it('Skeleton é decorativo; PageSkeleton anuncia carregamento com N linhas', () => {
    const { container } = render(<Skeleton className="h-4" />)
    expect(container.firstElementChild).toHaveAttribute('aria-hidden', 'true')

    render(<PageSkeleton rows={3} />)
    const loading = screen.getByLabelText('Carregando')
    expect(loading).toHaveAttribute('aria-busy', 'true')
    expect(loading.querySelectorAll('.h-12')).toHaveLength(3)
  })

  it('PageSkeleton tem 5 linhas por default', () => {
    render(<PageSkeleton />)
    expect(screen.getByLabelText('Carregando').querySelectorAll('.h-12')).toHaveLength(5)
  })
})

describe('NotFoundPage', () => {
  it('mostra o endereço que não existe e o caminho de volta', () => {
    render(
      <MemoryRouter initialEntries={['/u/abc/nao-existe']}>
        <NotFoundPage />
      </MemoryRouter>,
    )
    expect(screen.getByRole('heading', { level: 1, name: 'Página não encontrada' })).toBeInTheDocument()
    expect(screen.getByText(/“\/u\/abc\/nao-existe”/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Voltar ao início' })).toHaveAttribute('href', '/')
  })
})
