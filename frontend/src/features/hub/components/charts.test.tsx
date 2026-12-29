import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { emptyAttendanceCounts } from '@/entities/timeclock'
import { hubHours, hubUnit } from '@/test/hub-overview'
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

const known = { units: 1, unitsWithoutSchedule: 0 }
const coverage: CoverageDay[] = [
  { ...known, day: '2026-11-16', demanded: 5, filled: 4, coverage: 0.8 },
  { ...known, day: '2026-11-17', demanded: 11, filled: 11, coverage: 1 },
  { ...known, day: '2026-11-18', demanded: 10, filled: 5, coverage: 0.5 },
]

const usage: UsageDay[] = [
  { ...known, day: '2026-11-16', fixedMinutes: 960, onDemandMinutes: 0, extraPeriodMinutes: 0 },
  { ...known, day: '2026-11-17', fixedMinutes: 2160, onDemandMinutes: 300, extraPeriodMinutes: 120 },
]

const hours: HoursRow[] = Array.from({ length: 10 }, (_, i) => ({
  ...hubHours({ unit_id: i < 8 ? 'u1' : 'u2', employee_id: `e${i}`, display_name: `Pessoa ${i + 1}` }),
  on_demand: i === 9,
  contracted_minutes: i === 9 ? null : 2400,
  scheduled_minutes: 3000 - i * 120,
  worked_minutes: 1000,
  compared_minutes: 1080,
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
    render(<CoverageCard series={[{ ...known, day: '2026-11-17', demanded: 11, filled: 11, coverage: 1 }]} />)
    expect(screen.getByText(/11 de 11 vagas preenchidas no período \(100%\)\./)).toBeInTheDocument()
    expect(screen.queryByText(/Menor cobertura/)).not.toBeInTheDocument()
  })

  it('dia sem escala fica sem barra e a tabela diz que não se sabe', () => {
    const unknown = { demanded: null, filled: null, coverage: null }
    const { container } = render(
      <CoverageCard
        series={[
          ...coverage.slice(0, 1),
          { ...unknown, day: '2026-11-17', units: 1, unitsWithoutSchedule: 1 },
          { day: '2026-11-18', units: 3, unitsWithoutSchedule: 2, demanded: 4, filled: 4, coverage: 1 },
        ]}
      />,
    )
    expect(bars(container)).toBe(4)
    const row = screen.getByText('Sem escala').closest('tr')
    if (!row) throw new Error('linha ausente')
    expect(within(row).getAllByText('—')).toHaveLength(3)
    expect(screen.getByText('2 unidades sem escala')).toBeInTheDocument()
  })

  it('sob demanda e período extra: três partes empilhadas, em dois números que não se somam', () => {
    const { container } = render(<UsageCard series={usage} />)
    // Segmento zerado não desenha.
    expect(bars(container)).toBe(4)
    expect(
      screen.getByText(
        'Sob demanda: 8% das horas escaladas no período, 5h de 59h. Período extra de quem tem jornada fixa: 2h.',
      ),
    ).toBeInTheDocument()
    const table = screen.getByRole('table')
    expect(within(table).getByText('36h')).toBeInTheDocument()
    expect(within(table).getByText('5h')).toBeInTheDocument()
    expect(within(table).getByText('2h')).toBeInTheDocument()
  })

  it('distingue nenhuma hora escalada de nenhuma escala', () => {
    const none = { ...known, day: '2026-11-16' }
    const { unmount } = render(<UsageCard series={[{ ...none, fixedMinutes: 0, onDemandMinutes: 0, extraPeriodMinutes: 0 }]} />)
    expect(screen.getByText('Nenhuma hora escalada no período.')).toBeInTheDocument()
    unmount()
    render(<UsageCard series={[{ ...none, fixedMinutes: null, onDemandMinutes: null, extraPeriodMinutes: null }]} />)
    expect(screen.getByText('Nenhum dia do período tem escala.')).toBeInTheDocument()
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

  it('horas desconhecidas aparecem como traço, com o motivo ao lado', () => {
    const base = hubHours({ unit_id: 'u1', employee_id: 'e1', display_name: 'Ana', contracted_minutes: 2640, scheduled_minutes: 2700 })
    render(
      <HoursCard
        rows={[
          { ...base, extra_period_minutes: 120, unknown_shifts: 2, balance: -60 },
          { ...base, employee_id: 'e2', display_name: 'Bia', worked_minutes: 0, compared_minutes: 300, unscheduled_minutes: 90, balance: 60 },
        ]}
      />,
    )
    const table = within(screen.getByRole('table'))
    const ana = table.getByText('Ana').closest('tr')
    const bia = table.getByText('Bia').closest('tr')
    if (!ana || !bia) throw new Error('linha ausente')
    expect(within(ana).getByText('—')).toBeInTheDocument()
    expect(within(ana).getByText('2 turnos sem apuração')).toBeInTheDocument()
    expect(within(ana).getByText('2h de período extra')).toBeInTheDocument()
    // Quem faltou tem zero hora cumprida, e isso se sabe.
    expect(within(bia).getByText('0min')).toBeInTheDocument()
    expect(within(bia).getByText('de 5h previstas')).toBeInTheDocument()
    expect(within(bia).getByText('mais 1h30 fora da escala')).toBeInTheDocument()
  })

  it('horas com pouca gente descreve o total em vez do recorte', () => {
    render(<HoursCard rows={hours.slice(0, 1)} />)
    expect(screen.getByText(/1 pessoa no período\. 1 está escalada acima da carga contratada e 0 abaixo\./)).toBeInTheDocument()
    expect(screen.queryByRole('columnheader', { name: 'Unidade' })).not.toBeInTheDocument()
  })

  it('previsto × realizado: uma barra por status com turnos e a pontualidade no resumo', () => {
    const counts = { on_time: 12, late: 3, early_leave: 1, absent: 2, incomplete: 2, unscheduled: 1, pending: 4 }
    const { container } = render(
      <MemoryRouter>
        <AttendanceCard counts={counts} units={[hubUnit({ unit_id: 'u1', name: 'Centro' })]} timeclockHref="/u/u1/ponto" />
      </MemoryRouter>,
    )
    expect(bars(container)).toBe(7)
    expect(screen.getByText(/Pontualidade de 67%: 12 de 18 turnos já apurados/)).toBeInTheDocument()
    expect(screen.getByText(/Fora da conta: 2 batidas esquecidas/)).toBeInTheDocument()
    const table = screen.getByRole('table')
    const late = within(table).getByText('Atrasos').closest('tr')
    if (!late) throw new Error('linha ausente')
    expect(within(late).getByText('3')).toBeInTheDocument()
    expect(within(late).getByText('12%')).toBeInTheDocument()
    expect(screen.queryByRole('note')).not.toBeInTheDocument()
  })

  it.each([
    ['sem relógio', { has_clock: false }, 'Sem relógio de ponto configurado', false],
    ['relógio nunca lido', {}, 'O ponto ainda não foi sincronizado', true],
    ['lido, e nada apurado', { last_sync_at: '2026-11-16T12:00:00Z' }, 'Nenhum turno apurado no período', true],
  ])('previsto × realizado %s troca o gráfico pela orientação do caso', (_label, unit, title, opensTimeclock) => {
    const { container } = render(
      <MemoryRouter>
        <AttendanceCard
          counts={{ ...emptyAttendanceCounts(), pending: 58 }}
          units={[hubUnit({ unit_id: 'u1', name: 'Centro', ...unit })]}
          timeclockHref="/u/u1/ponto"
        />
      </MemoryRouter>,
    )
    expect(bars(container)).toBe(0)
    expect(screen.getByText(title)).toBeInTheDocument()
    expect(screen.getByText(/58 turnos sem desfecho no período/)).toBeInTheDocument()
    expect(screen.queryAllByRole('link', { name: 'Abrir o ponto' })).toHaveLength(opensTimeclock ? 1 : 0)
  })
})
