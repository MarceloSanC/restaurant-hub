import { CircleAlert, TriangleAlert } from 'lucide-react'
import type { AssignmentResult, DemandResult } from '@/shared/api/schema'
import { formatMinutes } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { coverageLabel, coverageTone, type Coverage } from '../lib/schedule-view'

/** Indicador de cobertura (vagas ocupadas / pedidas) — sempre com texto, nunca só cor. */
export function CoverageBadge({ coverage, short = false }: { coverage: Coverage; short?: boolean }) {
  const label = coverageLabel(coverage)
  return (
    <Badge variant={coverageTone(coverage)} title={label}>
      {short && coverage.demanded > 0 ? `${coverage.filled}/${coverage.demanded}` : label}
    </Badge>
  )
}

/**
 * Demanda órfã: a função deixou de valer na unidade depois de gravada (D-ORPHAN do backend).
 * Fica na escala e não trava a edição; o servidor recusa aumentar as vagas dela.
 */
export function OrphanBadge({ demand }: { demand: Pick<DemandResult, 'function_enabled_in_unit'> }) {
  if (demand.function_enabled_in_unit) return null
  return (
    <Badge variant="warning" title="A função não vale mais nesta unidade: dá para reduzir ou retirar a demanda, não aumentar">
      <TriangleAlert aria-hidden />
      Função fora da unidade
    </Badge>
  )
}

/** `2/3` de uma demanda: descoberta em destaque, excedida sinalizada. */
export function DemandFill({ demand }: { demand: Pick<DemandResult, 'quantity' | 'assignments'> }) {
  const filled = demand.assignments.length
  const variant = filled < demand.quantity ? 'warning' : filled > demand.quantity ? 'info' : 'positive'
  const hint =
    filled < demand.quantity
      ? `${demand.quantity - filled} em aberto`
      : filled > demand.quantity
        ? `${filled - demand.quantity} acima da demanda`
        : 'completa'
  return (
    <Badge variant={variant} className="tabular" title={`${filled} de ${demand.quantity} — ${hint}`}>
      {filled}/{demand.quantity}
      <span className="sr-only"> — {hint}</span>
    </Badge>
  )
}

/** Conteúdo de um chip de alocação: nome, horas (do servidor) e as marcas. */
export function AssignmentSummary({
  assignment,
  flag,
  className,
}: {
  assignment: AssignmentResult
  /** Citada por alguma violação da escala. */
  flag?: 'block' | 'warn'
  className?: string
}) {
  return (
    <span className={cn('flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5 text-left', className)}>
      {flag === 'block' && <CircleAlert className="size-3.5 shrink-0 text-negative" aria-label="Com bloqueio" />}
      {flag === 'warn' && <TriangleAlert className="size-3.5 shrink-0 text-warning-text" aria-label="Com aviso" />}
      <span className="truncate font-medium text-foreground">{assignment.display_name}</span>
      <span className="tabular text-muted-foreground">{formatMinutes(assignment.worked_minutes)}</span>
      {!assignment.counts_toward_workload && (
        <Badge variant="info" title="Extra: as horas não contam para a carga contratada">
          extra
        </Badge>
      )}
      {assignment.function_exception && (
        <Badge variant="warning" title="Alocado numa função que não tinha no cadastro">
          fora da função
        </Badge>
      )}
      {assignment.break_minutes !== null && (
        <Badge variant="outline" title="Intervalo próprio desta alocação">
          intervalo {formatMinutes(assignment.break_minutes)}
        </Badge>
      )}
    </span>
  )
}
