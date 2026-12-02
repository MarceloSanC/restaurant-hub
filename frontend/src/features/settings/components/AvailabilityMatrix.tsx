import { PLANNED } from '@/shared/api/planned'
import { plural } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'

const ENTRIES = Object.entries(PLANNED).map(([key, planned]) => ({ key, ...planned }))
const GAPS = ENTRIES.filter((entry) => entry.stage === null).length

/**
 * Matriz de disponibilidade — gerada do registro `PLANNED` (a mesma fonte que marca cada
 * chamada prevista), então nunca diverge do que as telas realmente fazem.
 */
export function AvailabilityMatrix({ mode }: { mode: 'mock' | 'live' }) {
  return (
    <Table>
      <TableCaption className="text-left">
        {plural(ENTRIES.length, 'recurso previsto', 'recursos previstos')}: {ENTRIES.length - GAPS} com Stage definida no
        roadmap do backend e {GAPS} {GAPS === 1 ? 'lacuna' : 'lacunas'} ainda sem Stage.
      </TableCaption>
      <TableHeader>
        <TableRow>
          <TableHead>Recurso</TableHead>
          <TableHead>Entrega no backend</TableHead>
          <TableHead>Nesta interface</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {ENTRIES.map((entry) => (
          <TableRow key={entry.key}>
            <TableCell className="min-w-56">{entry.title}</TableCell>
            <TableCell className="whitespace-nowrap">
              {entry.stage ? <span className="tabular">Stage {entry.stage}</span> : <Badge variant="warning">Lacuna — sem Stage</Badge>}
            </TableCell>
            <TableCell className="whitespace-nowrap">
              {mode === 'mock' ? (
                <Badge variant="info">Prévia com dados de exemplo</Badge>
              ) : (
                <Badge variant="neutral">Em desenvolvimento</Badge>
              )}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
