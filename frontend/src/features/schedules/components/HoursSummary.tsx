import type { BandResult } from '@/shared/api/planned'
import type { Employee } from '@/shared/api/schema'
import { DASH, formatMinutes } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { hoursRows } from '../lib/schedule-view'

/** Horas escaladas × carga contratada por pessoa. As horas vêm do servidor. */
export function HoursSummary({ bands, employees }: { bands: BandResult[]; employees: Employee[] }) {
  const rows = hoursRows(bands, employees)
  return (
    <Table>
      <TableCaption>
        “Conta para a carga” exclui os turnos marcados como extra. O saldo compara esse total com a carga contratada.
      </TableCaption>
      <TableHeader>
        <TableRow>
          <TableHead>Funcionário</TableHead>
          <TableHead>Jornada</TableHead>
          <TableHead className="text-right">Escalado</TableHead>
          <TableHead className="text-right">Conta para a carga</TableHead>
          <TableHead className="text-right">Saldo</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => {
          const balance = row.contracted === null ? null : row.counted - row.contracted
          return (
            <TableRow key={row.id}>
              <TableCell className="font-medium">{row.name}</TableCell>
              <TableCell className="text-muted-foreground">{row.workload}</TableCell>
              <TableCell className="tabular text-right">{formatMinutes(row.scheduled)}</TableCell>
              <TableCell className="tabular text-right">{formatMinutes(row.counted)}</TableCell>
              <TableCell
                className={cn(
                  'tabular text-right',
                  balance !== null && balance > 0 && 'font-medium text-warning-text',
                  balance !== null && balance < 0 && 'text-muted-foreground',
                )}
              >
                {balance === null ? DASH : balance > 0 ? `+${formatMinutes(balance)}` : formatMinutes(balance)}
              </TableCell>
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}
