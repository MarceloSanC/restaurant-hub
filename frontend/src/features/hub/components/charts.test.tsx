import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { emptyAttendanceCounts } from '@/entities/timeclock'
import type { CoverageDay, HoursRow, UsageDay } from '../series'
import { AttendanceCard } from './AttendanceCard'
import { ChartFrame, ChartLegend, ChartTooltip } from './chart-kit'
import { CoverageCard } from './CoverageCard'
import { HoursCard } from './HoursCard'
import { UsageCard } from './UsageCard'

/**
 * O jsdom não tem layout: aqui o ResizeObserver "mede" 640 px para os gráficos desenharem
 * de verdade. Nos testes de página a moldura fica com largura 0 e só o resumo é renderizado.
 */
class SizedResizeObserver {
  private readonly callback: ResizeObserverCallback
  constructor(callback: ResizeObserverCallback) {
    this.callback = callback
  }
  observe() {
    this.callback([], this as unknown as ResizeObserver)
  }
  unobserve() {}
  disconnect() {}
}

const bars = (container: HTMLElement) => container.querySelectorAll('.recharts-bar-rectangle').length

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', SizedResizeObserver)
  vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(640)
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const coverage: CoverageDay[] = [
  { day: '2026-11-16', demanded: 5, filled: 4, coverage: 0.8 },
  { day: '2026-11-17', demanded: 11, filled: 11, coverage: 1 },
  { day: '2026-11-18', demanded: 10, filled: 5, coverage: 0.5 },
]

const usage: UsageDay[] = [
  { day: '2026-11-16', fixedMinutes: 960, onDemandMinutes: 0, share: 0 },
  { day: '2026-11-17', fixedMinutes: 2160, onDemandMinutes: 300, share: 300 / 2460 },
]

const hours: HoursRow[] = Array.from({ length: 10 }, (_, i) => ({
  unit_id: i < 8 ? 'u1' : 'u2',
  employee_id: `e${i}`,
  display_name: `Pessoa ${i + 1}`,
  contracted_minutes: i === 9 ? null : 2400,
  scheduled_minutes: 3000 - i * 120,
  worked_minutes: 1000,
  balance: i === 9 ? null : 600 - i * 120,
}))

describe('ChartFrame', () => {
  it('só desenha o gráfico quando a moldura tem largura', () => {
    const draw = vi.fn(({ width, height }: { width: number; height: number }) => <p>{`${width}x${height}`}</p>)
    render(<ChartFrame height={200}>{draw}</ChartFrame>)
    expect(screen.getByText('640x200')).toBeInTheDocument()

    vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(0)
    const hidden = vi.fn(() => <p>não desenha</p>)
    render(<ChartFrame>{hidden}</ChartFrame>)
    expect(hidden).not.toHaveBeenCalled()
    expect(screen.queryByText('não desenha')).not.toBeInTheDocument()
  })
})

describe('ChartLegend / ChartTooltip', () => {
  it('a legenda lista as séries em texto, com a cor só como marcador', () => {
    render(
      <ChartLegend
        items={[
          { label: 'Vagas pedidas', color: 'var(--chart-1)' },
          { label: 'Vagas preenchidas', color: 'var(--chart-2)' },
        ]}
      />,
    )
    const legend = screen.getByRole('list', { name: 'Legenda' })
    expect(within(legend).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Vagas pedidas', 'Vagas preenchidas'])
  })

  it('o tooltip formata rótulo e valores e some quando inativo', () => {
    const payload = [
      { name: 'Vagas pedidas', value: 11, color: 'var(--chart-1)' },
      { name: 'Vagas preenchidas', value: 1, color: 'var(--chart-2)' },
    ]
    const formatValue = (value: number) => `${value} vaga(s)`
    const { rerender, container } = render(
      <ChartTooltip active label="ter, 17/11" payload={payload} formatValue={formatValue} formatLabel={(label) => `Dia ${label}`} />,
    )
    expect(screen.getByText('Dia ter, 17/11')).toBeInTheDocument()
    expect(screen.getByText('11 vaga(s)')).toBeInTheDocument()
    expect(screen.getByText('1 vaga(s)')).toBeInTheDocument()

    rerender(<ChartTooltip active label={undefined} payload={payload} formatValue={formatValue} />)
    expect(screen.queryByText(/Dia/)).not.toBeInTheDocument()
    expect(screen.getByText('Vagas pedidas')).toBeInTheDocument()

    rerender(<ChartTooltip active={false} label="x" payload={payload} formatValue={formatValue} />)
    expect(container).toBeEmptyDOMElement()
    rerender(<ChartTooltip active label="x" payload={[]} formatValue={formatValue} />)
    expect(container).toBeEmptyDOMElement()
  })
})

describe('cartões de gráfico', () => {
  it('cobertura: duas barras por dia, legenda e resumo com o pior dia', () => {
    const { container } = render(<CoverageCard series={coverage} />)
    expect(bars(container)).toBe(6)
    expect(within(screen.getByRole('list', { name: 'Legenda' })).getAllByRole('listitem')).toHaveLength(2)
    expect(screen.getByText(/20 de 26 vagas preenchidas no período \(77%\)\./)).toBeInTheDocument()
    expect(screen.getByText(/Menor cobertura: .*18\/11, com 5 de 10 \(50%\)\./)).toBeInTheDocument()
    // O desenho é decorativo; a tabela carrega os mesmos números.
    expect(container.querySelector('svg')?.closest('[aria-hidden="true"]')).not.toBeNull()
    expect(within(screen.getByRole('table')).getAllByRole('row')).toHaveLength(4)
  })

  it('cobertura cheia não aponta pior dia', () => {
    render(<CoverageCard series={[{ day: '2026-11-17', demanded: 11, filled: 11, coverage: 1 }]} />)
    expect(screen.getByText(/11 de 11 vagas preenchidas no período \(100%\)\./)).toBeInTheDocument()
    expect(screen.queryByText(/Menor cobertura/)).not.toBeInTheDocument()
  })

  it('extras: barras empilhadas por dia e a fatia de extras no resumo', () => {
    const { container } = render(<UsageCard series={usage} />)
    // Dia sem extras desenha só o segmento de jornada fixa.
    expect(bars(container)).toBe(3)
    expect(screen.getByText('Extras respondem por 9% das horas escaladas no período: 5h de 57h.')).toBeInTheDocument()
    const table = screen.getByRole('table')
    expect(within(table).getByText('36h')).toBeInTheDocument()
    expect(within(table).getByText('12%')).toBeInTheDocument()
  })

  it('extras sem horas escaladas diz isso em vez de dividir por zero', () => {
    render(<UsageCard series={[]} />)
    expect(screen.getByText('Nenhuma hora escalada no período.')).toBeInTheDocument()
  })

  it('horas: o gráfico fica com as 8 pessoas mais escaladas e a tabela com todas', () => {
    const { container } = render(<HoursCard rows={hours} unitNames={new Map([['u1', 'Centro']])} />)
    expect(bars(container)).toBe(24)
    expect(screen.getByText(/O gráfico mostra as 8 pessoas com mais horas escaladas, de 10\./)).toBeInTheDocument()
    expect(screen.getByText(/5 estão escaladas acima da carga contratada e 3 abaixo\./)).toBeInTheDocument()
    const table = screen.getByRole('table')
    expect(within(table).getAllByRole('row')).toHaveLength(11)
    expect(within(table).getAllByText('Centro')).toHaveLength(8)
    // Unidade fora do mapa e pessoa sob demanda não quebram a linha.
    const last = within(table).getByText('Pessoa 10').closest('tr')
    if (!last) throw new Error('linha ausente')
    expect(within(last).getByText('Sob demanda')).toBeInTheDocument()
    expect(within(last).getAllByText('—')).toHaveLength(2)
    expect(within(table).getByText('+10h')).toBeInTheDocument()
    expect(within(table).getByText('-2h')).toBeInTheDocument()
  })

  it('horas com pouca gente descreve o total em vez do recorte', () => {
    render(<HoursCard rows={hours.slice(0, 1)} />)
    expect(screen.getByText(/1 pessoa no período\. 1 está escalada acima da carga contratada e 0 abaixo\./)).toBeInTheDocument()
    expect(screen.queryByRole('columnheader', { name: 'Unidade' })).not.toBeInTheDocument()
  })

  it('previsto × realizado: uma barra por status com turnos e a pontualidade no resumo', () => {
    const counts = { on_time: 12, late: 3, early_leave: 1, absent: 2, unscheduled: 1, pending: 6 }
    const { container } = render(
      <MemoryRouter>
        <AttendanceCard counts={counts} timeclockHref="/u/u1/ponto" />
      </MemoryRouter>,
    )
    expect(bars(container)).toBe(6)
    expect(screen.getByText(/Pontualidade de 67%: 12 de 18 turnos já apurados/)).toBeInTheDocument()
    const table = screen.getByRole('table')
    const late = within(table).getByText('Atrasos').closest('tr')
    if (!late) throw new Error('linha ausente')
    expect(within(late).getByText('3')).toBeInTheDocument()
    expect(within(late).getByText('12%')).toBeInTheDocument()
    expect(screen.queryByText('Sem marcações importadas no período')).not.toBeInTheDocument()
  })

  it('previsto × realizado sem ponto importado troca o gráfico pela orientação', () => {
    const { container } = render(
      <MemoryRouter>
        <AttendanceCard counts={{ ...emptyAttendanceCounts(), pending: 58 }} />
      </MemoryRouter>,
    )
    expect(bars(container)).toBe(0)
    expect(screen.getByText('Sem marcações importadas no período')).toBeInTheDocument()
    expect(screen.getByText(/58 turnos do período estão pendentes/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Abrir o ponto' })).not.toBeInTheDocument()
  })
})
