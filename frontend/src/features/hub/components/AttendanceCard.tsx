import { Bar, BarChart, LabelList, Tooltip, XAxis, YAxis } from 'recharts'
import { Link } from 'react-router-dom'
import type { AttendanceStatus } from '@/shared/api/planned'
import { formatNumber, formatPercent, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { ATTENDANCE_STATUS_INFO, punctualityOf } from '@/entities/timeclock'
import { AXIS_TICK, BAR_RADIUS_RIGHT, BAR_SIZE, CURSOR_FILL, seriesColor } from '../chart-theme'
import { attendanceSeries } from '../series'
import { ChartFrame, ChartSummary, ChartTooltip } from './chart-kit'

const formatShifts = (value: number) => plural(value, 'turno', 'turnos')

/** Previsto × realizado do período: quantos turnos caíram em cada status do ponto. */
export function AttendanceCard({
  counts,
  timeclockHref,
  className,
}: {
  counts: Record<AttendanceStatus, number>
  /** Link para o ponto da unidade (ausente na Unidade Geral). */
  timeclockHref?: string
  className?: string
}) {
  const slices = attendanceSeries(counts)
  const settled = counts.on_time + counts.late + counts.early_leave + counts.absent
  const punctuality = punctualityOf(counts)
  const imported = settled + counts.unscheduled > 0
  const data = slices.map((slice) => ({ label: ATTENDANCE_STATUS_INFO[slice.status].plural, count: slice.count }))

  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle>Previsto × realizado</CardTitle>
        <CardDescription>Como os turnos do período ficaram segundo as marcações do ponto.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {!imported ? (
          <Callout
            tone="warning"
            title="Sem marcações importadas no período"
            action={
              timeclockHref && (
                <Button asChild variant="outline" size="sm">
                  <Link to={timeclockHref}>Abrir o ponto</Link>
                </Button>
              )
            }
          >
            O realizado aparece depois de sincronizar o ponto da unidade com o Control iD. Por enquanto os{' '}
            {formatShifts(counts.pending)} do período estão pendentes.
          </Callout>
        ) : (
          <>
            <ChartFrame height={slices.length * 34 + 8}>
              {({ width, height }) => (
                <BarChart layout="vertical" width={width} height={height} data={data} margin={{ top: 0, right: 40, bottom: 0, left: 0 }}>
                  <XAxis type="number" hide allowDecimals={false} />
                  <YAxis type="category" dataKey="label" tick={AXIS_TICK} axisLine={false} tickLine={false} width={150} />
                  <Tooltip
                    cursor={CURSOR_FILL}
                    content={(props) => (
                      <ChartTooltip active={props.active} label={props.label} payload={props.payload} formatValue={formatShifts} />
                    )}
                  />
                  <Bar dataKey="count" name="Turnos" fill={seriesColor(1)} radius={BAR_RADIUS_RIGHT} maxBarSize={BAR_SIZE} isAnimationActive={false}>
                    <LabelList dataKey="count" position="right" fill="var(--foreground)" fontSize={12} />
                  </Bar>
                </BarChart>
              )}
            </ChartFrame>
            <ChartSummary>
              Pontualidade de {formatPercent(punctuality)}: {formatNumber(counts.on_time)} de {formatShifts(settled)} já apurados
              foram cumpridos no horário.
            </ChartSummary>
          </>
        )}
        <div className="rounded-md border border-border">
          <Table>
            <TableCaption className="sr-only">Turnos do período por status do ponto</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Turnos</TableHead>
                <TableHead className="text-right">Participação</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {slices.map((slice) => {
                const info = ATTENDANCE_STATUS_INFO[slice.status]
                const Icon = info.icon
                return (
                  <TableRow key={slice.status}>
                    <TableCell>
                      <span className="flex items-center gap-2">
                        <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                        {info.plural}
                      </span>
                    </TableCell>
                    <TableCell className="tabular text-right">{formatNumber(slice.count)}</TableCell>
                    <TableCell className="tabular text-right">{formatPercent(slice.share)}</TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </div>
      </CardContent>
    </Card>
  )
}
