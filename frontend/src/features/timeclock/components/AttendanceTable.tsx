import type { AttendanceRow, TimeclockSettings } from '@/shared/api/schema'
import { formatDayShort, formatMinutes, formatTime } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { differenceOf, formatDifference } from '../summary'
import { AttendanceStatusBadge } from './AttendanceStatusBadge'

const rowKey = (row: AttendanceRow) => row.assignment_id ?? `${row.employee_id}|${row.operational_day}`

function plannedText(row: AttendanceRow): string {
  return row.planned_start && row.planned_end ? `${formatTime(row.planned_start)}–${formatTime(row.planned_end)}` : 'Sem turno'
}

function actualText(row: AttendanceRow): string {
  if (!row.actual_in && !row.actual_out) {
    if (!row.linked) return 'Sem ligação'
    return row.status === 'pending' ? 'Aguardando' : 'Sem marcação'
  }
  // Em andamento o que falta ainda vem ("…"); esquecido, não se sabe ("?").
  const missing = row.status === 'pending' ? '…' : '?'
  return `${row.actual_in ? formatTime(row.actual_in) : missing}–${row.actual_out ? formatTime(row.actual_out) : missing}`
}

/** O que a coluna do realizado precisa explicar além das horas. */
function actualNote(row: AttendanceRow): string | null {
  if (!row.linked) return 'Falta dizer quem é no relógio'
  if (row.actual_in_inferred && row.actual_out_inferred) return 'entrada e saída estimadas'
  if (row.actual_in_inferred) return 'entrada estimada'
  return row.actual_out_inferred ? 'saída estimada' : null
}

/** Quanto passou da tolerância: quem chegou tarde e saiu cedo tem os dois. */
function deviations(row: AttendanceRow, tolerances: TimeclockSettings): string[] {
  const texts: string[] = []
  if (row.late_minutes !== null && row.late_minutes > tolerances.late_tolerance_minutes) {
    texts.push(`${formatMinutes(row.late_minutes)} de atraso`)
  }
  if (row.early_leave_minutes !== null && row.early_leave_minutes > tolerances.early_leave_tolerance_minutes) {
    texts.push(`saiu ${formatMinutes(row.early_leave_minutes)} antes`)
  }
  return texts
}

function StatusCell({ row, tolerances, className }: { row: AttendanceRow; tolerances: TimeclockSettings; className?: string }) {
  return (
    <div className={cn('flex flex-col gap-1', className)}>
      <AttendanceStatusBadge status={row.status} />
      {deviations(row, tolerances).map((text) => (
        <span key={text} className="tabular text-xs text-muted-foreground">
          {text}
        </span>
      ))}
    </div>
  )
}

function differenceTone(minutes: number | null): string {
  if (minutes === null || minutes === 0) return 'text-muted-foreground'
  return minutes < 0 ? 'text-negative' : 'text-foreground'
}

/**
 * Previsto × realizado linha a linha: tabela a partir de `md`, cartões no celular. As duas
 * formas mostram os mesmos campos — só uma fica visível por vez.
 */
export function AttendanceTable({
  rows,
  tolerances,
  caption,
}: {
  rows: readonly AttendanceRow[]
  tolerances: TimeclockSettings
  caption: string
}) {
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
                    {Boolean(row.worked_minutes) && (
                      <span className="ml-2 text-xs text-muted-foreground">{formatMinutes(row.worked_minutes)}</span>
                    )}
                    {actualNote(row) && <span className="block text-xs text-muted-foreground">{actualNote(row)}</span>}
                  </TableCell>
                  <TableCell className={cn('tabular text-right whitespace-nowrap', differenceTone(difference))}>
                    {formatDifference(difference)}
                  </TableCell>
                  <TableCell>
                    <StatusCell row={row} tolerances={tolerances} className="items-start" />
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
                <StatusCell row={row} tolerances={tolerances} className="shrink-0 items-end" />
              </div>
              <dl className="tabular grid grid-cols-3 gap-2 text-sm">
                <div className="flex flex-col">
                  <dt className="text-xs text-muted-foreground">Previsto</dt>
                  <dd>{plannedText(row)}</dd>
                </div>
                <div className="flex flex-col">
                  <dt className="text-xs text-muted-foreground">Realizado</dt>
                  <dd>
                    {actualText(row)}
                    {actualNote(row) && <span className="block text-xs text-muted-foreground">{actualNote(row)}</span>}
                  </dd>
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
