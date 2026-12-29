import { Bar, BarChart, LabelList, Tooltip, XAxis, YAxis } from 'recharts'
import { Link } from 'react-router-dom'
import type { AttendanceStatus, HubUnit } from '@/shared/api/schema'
import { formatNumber, formatPercent, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { ATTENDANCE_STATUS_INFO, punctualityOf, settledShifts } from '@/entities/timeclock'
import { AXIS_TICK, BAR_RADIUS_RIGHT, BAR_SIZE, CURSOR_FILL, seriesColor } from '../chart-theme'
import { attendanceSeries } from '../series'
import { ChartFrame, ChartSummary, ChartTooltip } from './chart-kit'

const formatShifts = (value: number) => plural(value, 'turno', 'turnos')

/** Por que nenhum turno do período tem desfecho, e o que fazer. */
function whyNothingSettled(units: readonly HubUnit[]): { title: string; text: string; openTimeclock: boolean } {
  const clocked = units.filter((unit) => unit.has_clock)
  if (clocked.length === 0) {
    return {
      title: 'Sem relógio de ponto configurado',
      text: 'O realizado sai das marcações do relógio, e quem o configura é o suporte do Restaurant Hub.',
      openTimeclock: false,
    }
  }
  if (clocked.every((unit) => unit.last_sync_at === null)) {
    return {
      title: 'O ponto ainda não foi sincronizado',
      text: 'O realizado aparece depois da primeira sincronização, na tela de Ponto da unidade.',
      openTimeclock: true,
    }
  }
  return {
    title: 'Nenhum turno apurado no período',
    text: 'Os turnos ainda vão acontecer, ou as marcações do relógio ainda não chegaram até eles.',
    openTimeclock: true,
  }
}

/** Previsto × realizado do período: quantos turnos caíram em cada status do ponto. */
export function AttendanceCard({
  counts,
  units,
  timeclockHref,
  className,
}: {
  counts: Record<AttendanceStatus, number>
  units: readonly HubUnit[]
  /** Link para o ponto da unidade (ausente na Unidade Geral e com o módulo Ponto desligado). */
  timeclockHref?: string
  className?: string
}) {
  const slices = attendanceSeries(counts)
  const settled = settledShifts(counts)
  const punctuality = punctualityOf(counts)
  const known = settled + counts.unscheduled + counts.incomplete > 0
  const missing = whyNothingSettled(units)
  const data = slices.map((slice) => ({ label: ATTENDANCE_STATUS_INFO[slice.status].plural, count: slice.count }))

  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle>Previsto × realizado</CardTitle>
        <CardDescription>Como os turnos do período ficaram segundo as marcações do ponto.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {!known ? (
          <Callout
            tone="warning"
            title={missing.title}
            action={
              missing.openTimeclock &&
              timeclockHref && (
                <Button asChild variant="outline" size="sm">
                  <Link to={timeclockHref}>Abrir o ponto</Link>
                </Button>
              )
            }
          >
            {missing.text} {counts.pending > 0 && `Por enquanto, ${formatShifts(counts.pending)} sem desfecho no período.`}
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
              {settled > 0
                ? `Pontualidade de ${formatPercent(punctuality)}: ${formatNumber(counts.on_time)} de ${formatShifts(settled)} já apurados foram cumpridos no horário.`
                : 'Nenhum turno escalado foi apurado ainda.'}
              {counts.incomplete > 0 &&
                ` Fora da conta: ${plural(counts.incomplete, 'batida esquecida', 'batidas esquecidas')}, que o relógio não deixa apurar.`}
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
