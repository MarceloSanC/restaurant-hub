import type { ReactNode } from 'react'
import { Bar, BarChart, CartesianGrid, Tooltip, XAxis, YAxis } from 'recharts'
import { DASH, formatMinutes, plural } from '@/shared/lib/format'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { AXIS_LINE, AXIS_TICK, BAR_RADIUS_RIGHT, CURSOR_FILL, GRID_STROKE, seriesColor, toHours } from '../chart-theme'
import type { HoursRow } from '../series'
import { ChartFrame, ChartLegend, ChartSummary, ChartTooltip } from './chart-kit'

/** Quantas pessoas cabem no gráfico sem virar ruído; a tabela abaixo traz todas. */
export const HOURS_TOP_N = 8

const SERIES = [
  { key: 'contracted', label: 'Contratadas', color: seriesColor(0) },
  { key: 'scheduled', label: 'Escaladas', color: seriesColor(1) },
  { key: 'worked', label: 'Cumpridas', color: seriesColor(2) },
] as const

const formatHours = (hours: number) => formatMinutes(Math.round(hours * 60))
const formatBalance = (minutes: number | null) =>
  minutes === null ? DASH : minutes > 0 ? `+${formatMinutes(minutes)}` : formatMinutes(minutes)

function Note({ children }: { children: ReactNode }) {
  return <span className="block text-xs text-muted-foreground">{children}</span>
}

/** Horas contratadas × escaladas × cumpridas por pessoa. */
export function HoursCard({
  rows,
  unitNames,
  className,
}: {
  rows: readonly HoursRow[]
  /** Na Unidade Geral a tabela ganha a coluna da unidade. */
  unitNames?: ReadonlyMap<string, string>
  className?: string
}) {
  const top = rows.slice(0, HOURS_TOP_N)
  const data = top.map((row) => ({
    name: row.display_name,
    contracted: toHours(row.contracted_minutes),
    scheduled: toHours(row.scheduled_minutes),
    worked: toHours(row.worked_minutes),
  }))
  const over = rows.filter((row) => row.balance !== null && row.balance > 0).length
  const under = rows.filter((row) => row.balance !== null && row.balance < 0).length

  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle>Horas por pessoa</CardTitle>
        <CardDescription>
          Carga contratada (proporcional aos dias com escala) × horas escaladas × horas cumpridas segundo o ponto. Quem é sob
          demanda não tem carga contratada.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <ChartLegend items={SERIES} />
        <ChartFrame height={Math.max(180, top.length * 46 + 36)}>
          {({ width, height }) => (
            <BarChart
              layout="vertical"
              width={width}
              height={height}
              data={data}
              barGap={2}
              barCategoryGap={8}
              margin={{ top: 0, right: 16, bottom: 0, left: 0 }}
            >
              <CartesianGrid stroke={GRID_STROKE} horizontal={false} />
              <XAxis type="number" tick={AXIS_TICK} axisLine={AXIS_LINE} tickLine={false} tickFormatter={(v: number) => `${v}h`} />
              <YAxis type="category" dataKey="name" tick={AXIS_TICK} axisLine={false} tickLine={false} width={128} />
              <Tooltip
                cursor={CURSOR_FILL}
                content={(props) => (
                  <ChartTooltip active={props.active} label={props.label} payload={props.payload} formatValue={formatHours} />
                )}
              />
              {SERIES.map((s) => (
                <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} radius={BAR_RADIUS_RIGHT} maxBarSize={10} isAnimationActive={false} />
              ))}
            </BarChart>
          )}
        </ChartFrame>
        <ChartSummary>
          {rows.length > HOURS_TOP_N
            ? `O gráfico mostra as ${HOURS_TOP_N} pessoas com mais horas escaladas, de ${rows.length}. `
            : `${plural(rows.length, 'pessoa', 'pessoas')} no período. `}
          {rows.some((row) => row.balance !== null) &&
            `${plural(over, 'está escalada acima', 'estão escaladas acima')} da carga contratada e ${plural(under, 'abaixo', 'abaixo')}.`}
        </ChartSummary>
        <div className="max-h-80 overflow-y-auto rounded-md border border-border">
          <Table>
            <TableCaption className="sr-only">Horas contratadas, escaladas e cumpridas por pessoa</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>Funcionário</TableHead>
                {unitNames && <TableHead>Unidade</TableHead>}
                <TableHead className="text-right">Contratadas</TableHead>
                <TableHead className="text-right">Escaladas</TableHead>
                <TableHead className="text-right">Cumpridas</TableHead>
                <TableHead className="text-right">Saldo da escala</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => (
                <TableRow key={`${row.unit_id}|${row.employee_id}`}>
                  <TableCell className="font-medium">{row.display_name}</TableCell>
                  {unitNames && <TableCell>{unitNames.get(row.unit_id) ?? DASH}</TableCell>}
                  <TableCell className="tabular text-right whitespace-nowrap">
                    {row.on_demand ? 'Sob demanda' : formatMinutes(row.contracted_minutes)}
                  </TableCell>
                  <TableCell className="tabular text-right whitespace-nowrap">
                    {formatMinutes(row.scheduled_minutes)}
                    {!row.on_demand && Boolean(row.extra_period_minutes) && (
                      <Note>{formatMinutes(row.extra_period_minutes)} de período extra</Note>
                    )}
                  </TableCell>
                  <TableCell className="tabular text-right whitespace-nowrap">
                    {formatMinutes(row.worked_minutes)}
                    {row.worked_minutes !== null && <Note>de {formatMinutes(row.compared_minutes)} previstas</Note>}
                    {row.unknown_shifts > 0 && <Note>{plural(row.unknown_shifts, 'turno sem apuração', 'turnos sem apuração')}</Note>}
                    {row.unscheduled_minutes !== null && <Note>mais {formatMinutes(row.unscheduled_minutes)} fora da escala</Note>}
                  </TableCell>
                  <TableCell className="tabular text-right">{formatBalance(row.balance)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </CardContent>
    </Card>
  )
}
