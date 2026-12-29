import { Bar, BarChart, CartesianGrid, Tooltip, XAxis, YAxis } from 'recharts'
import { formatDayShort, formatMinutes, formatPercent } from '@/shared/lib/format'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { AXIS_LINE, AXIS_TICK, BAR_RADIUS_UP, CURSOR_FILL, GRID_STROKE, seriesColor, toHours } from '../chart-theme'
import { ratio, sumKnown } from '@/entities/hub'
import type { UsageDay } from '../series'
import { ChartFrame, ChartLegend, ChartSummary, ChartTooltip } from './chart-kit'
import { DayCell } from './DayCell'

const SERIES = [
  { key: 'fixed', label: 'Jornada fixa', color: seriesColor(0) },
  { key: 'onDemand', label: 'Sob demanda', color: seriesColor(1) },
  { key: 'extraPeriod', label: 'Período extra da jornada fixa', color: seriesColor(2) },
] as const

const formatHours = (hours: number) => formatMinutes(Math.round(hours * 60))

/**
 * Horas escaladas por dia em três partes que não se repetem. Sob demanda e período extra são dois números:
 * nenhum texto os soma como "hora extra".
 */
export function UsageCard({ series, className }: { series: readonly UsageDay[]; className?: string }) {
  const onDemand = sumKnown(series.map((day) => day.onDemandMinutes))
  const extraPeriod = sumKnown(series.map((day) => day.extraPeriodMinutes))
  const total = sumKnown([sumKnown(series.map((day) => day.fixedMinutes)), onDemand, extraPeriod])
  const data = series.map((day) => ({
    label: formatDayShort(day.day),
    fixed: toHours(day.fixedMinutes),
    onDemand: toHours(day.onDemandMinutes),
    extraPeriod: toHours(day.extraPeriodMinutes),
  }))

  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle>Jornada fixa × extras por dia</CardTitle>
        <CardDescription>
          Horas escaladas por dia: jornada fixa dentro da carga, quem trabalha sob demanda e o período extra de quem tem
          jornada fixa, que não conta para a carga.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <ChartLegend items={SERIES} />
        <ChartFrame>
          {({ width, height }) => (
            <BarChart width={width} height={height} data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid stroke={GRID_STROKE} vertical={false} />
              <XAxis dataKey="label" tick={AXIS_TICK} axisLine={AXIS_LINE} tickLine={false} minTickGap={16} />
              <YAxis tick={AXIS_TICK} axisLine={false} tickLine={false} width={40} tickFormatter={(v: number) => `${v}h`} />
              <Tooltip
                cursor={CURSOR_FILL}
                content={(props) => (
                  <ChartTooltip active={props.active} label={props.label} payload={props.payload} formatValue={formatHours} />
                )}
              />
              {/* O contorno na cor do cartão abre o respiro de 2 px entre os segmentos empilhados. */}
              <Bar dataKey="fixed" name={SERIES[0].label} stackId="hours" fill={SERIES[0].color} stroke="var(--card)" strokeWidth={2} maxBarSize={22} isAnimationActive={false} />
              <Bar
                dataKey="onDemand"
                name={SERIES[1].label}
                stackId="hours"
                fill={SERIES[1].color}
                stroke="var(--card)"
                strokeWidth={2}
                maxBarSize={22}
                isAnimationActive={false}
              />
              <Bar
                dataKey="extraPeriod"
                name={SERIES[2].label}
                stackId="hours"
                fill={SERIES[2].color}
                stroke="var(--card)"
                strokeWidth={2}
                radius={BAR_RADIUS_UP}
                maxBarSize={22}
                isAnimationActive={false}
              />
            </BarChart>
          )}
        </ChartFrame>
        <ChartSummary>
          {total
            ? `Sob demanda: ${formatPercent(ratio(onDemand, total))} das horas escaladas no período, ${formatMinutes(onDemand)} de ${formatMinutes(total)}. Período extra de quem tem jornada fixa: ${formatMinutes(extraPeriod)}.`
            : total === 0
              ? 'Nenhuma hora escalada no período.'
              : 'Nenhum dia do período tem escala.'}
        </ChartSummary>
        <div className="max-h-64 overflow-y-auto rounded-md border border-border">
          <Table>
            <TableCaption className="sr-only">Horas escaladas por dia: jornada fixa, sob demanda e período extra</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>Dia</TableHead>
                <TableHead className="text-right">Jornada fixa</TableHead>
                <TableHead className="text-right">Sob demanda</TableHead>
                <TableHead className="text-right">Período extra</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {series.map((day) => (
                <TableRow key={day.day}>
                  <DayCell day={day} />
                  <TableCell className="tabular text-right">{formatMinutes(day.fixedMinutes)}</TableCell>
                  <TableCell className="tabular text-right">{formatMinutes(day.onDemandMinutes)}</TableCell>
                  <TableCell className="tabular text-right">{formatMinutes(day.extraPeriodMinutes)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </CardContent>
    </Card>
  )
}
