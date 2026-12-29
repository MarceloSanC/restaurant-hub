import { Bar, BarChart, CartesianGrid, Tooltip, XAxis, YAxis } from 'recharts'
import { formatDayShort, formatNumber, formatPercent, plural } from '@/shared/lib/format'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { AXIS_LINE, AXIS_TICK, BAR_RADIUS_UP, BAR_SIZE, CURSOR_FILL, GRID_STROKE, seriesColor } from '../chart-theme'
import { ratio, sumKnown } from '@/entities/hub'
import { worstCoverageDay, type CoverageDay } from '../series'
import { ChartFrame, ChartLegend, ChartSummary, ChartTooltip } from './chart-kit'
import { DayCell } from './DayCell'

const SERIES = [
  { key: 'demanded', label: 'Vagas pedidas', color: seriesColor(0) },
  { key: 'filled', label: 'Vagas preenchidas', color: seriesColor(1) },
] as const

const formatSlots = (value: number) => plural(value, 'vaga', 'vagas')

/** Cobertura da demanda por dia: vagas pedidas × preenchidas. */
export function CoverageCard({ series, className }: { series: readonly CoverageDay[]; className?: string }) {
  const demanded = sumKnown(series.map((day) => day.demanded))
  const filled = sumKnown(series.map((day) => day.filled))
  const worst = worstCoverageDay(series)
  const data = series.map((day) => ({ ...day, label: formatDayShort(day.day) }))

  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle>Cobertura da demanda por dia</CardTitle>
        <CardDescription>Vagas que a escala pede em cada dia e quantas têm alguém alocado.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <ChartLegend items={SERIES} />
        <ChartFrame>
          {({ width, height }) => (
            <BarChart width={width} height={height} data={data} barGap={2} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid stroke={GRID_STROKE} vertical={false} />
              <XAxis dataKey="label" tick={AXIS_TICK} axisLine={AXIS_LINE} tickLine={false} minTickGap={16} />
              <YAxis tick={AXIS_TICK} axisLine={false} tickLine={false} allowDecimals={false} width={32} />
              <Tooltip
                cursor={CURSOR_FILL}
                content={(props) => (
                  <ChartTooltip active={props.active} label={props.label} payload={props.payload} formatValue={formatSlots} />
                )}
              />
              {SERIES.map((s) => (
                <Bar
                  key={s.key}
                  dataKey={s.key}
                  name={s.label}
                  fill={s.color}
                  radius={BAR_RADIUS_UP}
                  maxBarSize={BAR_SIZE}
                  isAnimationActive={false}
                />
              ))}
            </BarChart>
          )}
        </ChartFrame>
        <ChartSummary>
          {demanded === null
            ? 'Nenhum dia do período tem escala.'
            : `${formatNumber(filled)} de ${formatSlots(demanded)} preenchidas no período (${formatPercent(ratio(filled, demanded))}).`}
          {worst && worst.coverage !== null && worst.coverage < 1 && (
            <>
              {' '}
              Menor cobertura: {formatDayShort(worst.day)}, com {formatNumber(worst.filled)} de {formatNumber(worst.demanded)} (
              {formatPercent(worst.coverage)}).
            </>
          )}
        </ChartSummary>
        <div className="max-h-64 overflow-y-auto rounded-md border border-border">
          <Table>
            <TableCaption className="sr-only">Cobertura da demanda por dia</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>Dia</TableHead>
                <TableHead className="text-right">Pedidas</TableHead>
                <TableHead className="text-right">Preenchidas</TableHead>
                <TableHead className="text-right">Cobertura</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {series.map((day) => (
                <TableRow key={day.day}>
                  <DayCell day={day} />
                  <TableCell className="tabular text-right">{formatNumber(day.demanded)}</TableCell>
                  <TableCell className="tabular text-right">{formatNumber(day.filled)}</TableCell>
                  <TableCell className="tabular text-right">{formatPercent(day.coverage)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </CardContent>
    </Card>
  )
}
