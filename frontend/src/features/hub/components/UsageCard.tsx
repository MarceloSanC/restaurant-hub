import { Bar, BarChart, CartesianGrid, Tooltip, XAxis, YAxis } from 'recharts'
import { formatDayShort, formatMinutes, formatPercent } from '@/shared/lib/format'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { AXIS_LINE, AXIS_TICK, BAR_RADIUS_UP, CURSOR_FILL, GRID_STROKE, seriesColor, toHours } from '../chart-theme'
import type { UsageDay } from '../series'
import { ChartFrame, ChartLegend, ChartSummary, ChartTooltip } from './chart-kit'

const SERIES = [
  { key: 'fixed', label: 'Jornada fixa', color: seriesColor(0) },
  { key: 'onDemand', label: 'Sob demanda (extras)', color: seriesColor(1) },
] as const

const formatHours = (hours: number) => formatMinutes(Math.round(hours * 60))

/** Uso de extras ao longo do tempo: horas escaladas de jornada fixa × sob demanda, por dia. */
export function UsageCard({ series, className }: { series: readonly UsageDay[]; className?: string }) {
  const fixed = series.reduce((sum, day) => sum + day.fixedMinutes, 0)
  const onDemand = series.reduce((sum, day) => sum + day.onDemandMinutes, 0)
  const total = fixed + onDemand
  const data = series.map((day) => ({
    label: formatDayShort(day.day),
    fixed: toHours(day.fixedMinutes),
    onDemand: toHours(day.onDemandMinutes),
  }))

  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle>Jornada fixa × extras por dia</CardTitle>
        <CardDescription>
          Horas escaladas por dia, separando quem tem jornada fixa de quem atua sob demanda ou em turno que não conta para a
          carga.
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
                radius={BAR_RADIUS_UP}
                maxBarSize={22}
                isAnimationActive={false}
              />
            </BarChart>
          )}
        </ChartFrame>
        <ChartSummary>
          {total > 0
            ? `Extras respondem por ${formatPercent(onDemand / total)} das horas escaladas no período: ${formatMinutes(onDemand)} de ${formatMinutes(total)}.`
            : 'Nenhuma hora escalada no período.'}
        </ChartSummary>
        <div className="max-h-64 overflow-y-auto rounded-md border border-border">
          <Table>
            <TableCaption className="sr-only">Horas escaladas de jornada fixa e sob demanda por dia</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>Dia</TableHead>
                <TableHead className="text-right">Jornada fixa</TableHead>
                <TableHead className="text-right">Sob demanda</TableHead>
                <TableHead className="text-right">Extras</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {series.map((day) => (
                <TableRow key={day.day}>
                  <TableCell className="whitespace-nowrap">{formatDayShort(day.day)}</TableCell>
                  <TableCell className="tabular text-right">{formatMinutes(day.fixedMinutes)}</TableCell>
                  <TableCell className="tabular text-right">{formatMinutes(day.onDemandMinutes)}</TableCell>
                  <TableCell className="tabular text-right">{formatPercent(day.share)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </CardContent>
    </Card>
  )
}
