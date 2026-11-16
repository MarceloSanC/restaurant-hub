import { formatMinutes, formatNumber, formatPercent } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import type { UnitComparisonRow } from '../series'

/** Unidade Geral: as unidades do restaurante lado a lado, com os mesmos indicadores. */
export function UnitComparisonCard({ rows }: { rows: readonly UnitComparisonRow[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Comparativo entre unidades</CardTitle>
        <CardDescription>Os mesmos indicadores, unidade por unidade, no período escolhido.</CardDescription>
      </CardHeader>
      <CardContent>
        <Table>
          <TableCaption className="sr-only">Comparativo dos indicadores do hub entre as unidades</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead>Unidade</TableHead>
              <TableHead className="text-right">Cobertura</TableHead>
              <TableHead className="text-right">Vagas preenchidas</TableHead>
              <TableHead className="text-right">Horas escaladas</TableHead>
              <TableHead className="text-right">Horas cumpridas</TableHead>
              <TableHead className="text-right">Uso de extras</TableHead>
              <TableHead className="text-right">Pontualidade</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map(({ unitId, name, totals }) => (
              <TableRow key={unitId}>
                <TableCell className="font-medium">
                  <span className="flex flex-wrap items-center gap-2">
                    {name}
                    {totals.demandedSlots === 0 && <Badge variant="neutral">Sem escala no período</Badge>}
                  </span>
                </TableCell>
                <TableCell className="tabular text-right">{formatPercent(totals.coverage)}</TableCell>
                <TableCell className="tabular text-right whitespace-nowrap">
                  {formatNumber(totals.filledSlots)} de {formatNumber(totals.demandedSlots)}
                </TableCell>
                <TableCell className="tabular text-right">{formatMinutes(totals.scheduledMinutes)}</TableCell>
                <TableCell className="tabular text-right">{formatMinutes(totals.workedMinutes)}</TableCell>
                <TableCell className="tabular text-right">{formatPercent(totals.onDemandShare)}</TableCell>
                <TableCell className="tabular text-right">{formatPercent(totals.punctuality)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  )
}
