import type { AttendanceRow } from '@/shared/api/planned'
import { formatDayShort, formatMinutes, formatTime } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { differenceOf, formatDifference } from '../summary'
import { AttendanceStatusBadge } from './AttendanceStatusBadge'

const rowKey = (row: AttendanceRow) => row.assignment_id ?? `${row.employee_id}|${row.actual_in ?? ''}`

function plannedText(row: AttendanceRow): string {
  return row.planned_start && row.planned_end ? `${formatTime(row.planned_start)}–${formatTime(row.planned_end)}` : 'Sem turno'
}

function actualText(row: AttendanceRow): string {
  if (!row.actual_in) return row.status === 'pending' ? 'Aguardando' : 'Sem marcação'
  return `${formatTime(row.actual_in)}–${row.actual_out ? formatTime(row.actual_out) : '…'}`
}

function differenceTone(minutes: number | null): string {
  if (minutes === null || minutes === 0) return 'text-muted-foreground'
  return minutes < 0 ? 'text-negative' : 'text-foreground'
}

/**
 * Previsto × realizado linha a linha: tabela a partir de `md`, cartões no celular. As duas
 * formas mostram os mesmos campos — só uma fica visível por vez.
 */
export function AttendanceTable({ rows, caption }: { rows: readonly AttendanceRow[]; caption: string }) {
  return (
    <>
      <div className="hidden md:block">
        <Table>
          <TableCaption className="sr-only">{caption}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead>Funcionário</TableHead>
              <TableHead>Dia</TableHead>
              <TableHead>Previsto</TableHead>
              <TableHead>Realizado</TableHead>
              <TableHead className="text-right">Diferença</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((row) => {
              const difference = differenceOf(row)
              return (
                <TableRow key={rowKey(row)}>
                  <TableCell className="font-medium">{row.display_name}</TableCell>
                  <TableCell className="whitespace-nowrap">{formatDayShort(row.operational_day)}</TableCell>
                  <TableCell className="tabular whitespace-nowrap">
                    {plannedText(row)}
                    {row.planned_minutes > 0 && (
                      <span className="ml-2 text-xs text-muted-foreground">{formatMinutes(row.planned_minutes)}</span>
                    )}
                  </TableCell>
                  <TableCell className="tabular whitespace-nowrap">
                    {actualText(row)}
                    {row.worked_minutes > 0 && (
                      <span className="ml-2 text-xs text-muted-foreground">{formatMinutes(row.worked_minutes)}</span>
                    )}
                  </TableCell>
                  <TableCell className={cn('tabular text-right whitespace-nowrap', differenceTone(difference))}>
                    {formatDifference(difference)}
                  </TableCell>
                  <TableCell>
                    <AttendanceStatusBadge status={row.status} />
                  </TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </div>

      <ul className="flex flex-col md:hidden" aria-label={caption}>
        {rows.map((row) => {
          const difference = differenceOf(row)
          return (
            <li key={rowKey(row)} className="flex flex-col gap-2 border-b border-border py-3 last:border-0">
              <div className="flex items-start justify-between gap-3">
                <div className="flex min-w-0 flex-col">
                  <span className="truncate text-sm font-medium">{row.display_name}</span>
                  <span className="text-xs text-muted-foreground">{formatDayShort(row.operational_day)}</span>
                </div>
                <AttendanceStatusBadge status={row.status} />
              </div>
              <dl className="tabular grid grid-cols-3 gap-2 text-sm">
                <div className="flex flex-col">
                  <dt className="text-xs text-muted-foreground">Previsto</dt>
                  <dd>{plannedText(row)}</dd>
                </div>
                <div className="flex flex-col">
                  <dt className="text-xs text-muted-foreground">Realizado</dt>
                  <dd>{actualText(row)}</dd>
                </div>
                <div className="flex flex-col text-right">
                  <dt className="text-xs text-muted-foreground">Diferença</dt>
                  <dd className={differenceTone(difference)}>{formatDifference(difference)}</dd>
                </div>
              </dl>
            </li>
          )
        })}
      </ul>
    </>
  )
}
