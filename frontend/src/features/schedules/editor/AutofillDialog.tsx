import { useQuery } from '@tanstack/react-query'
import { Sparkles } from 'lucide-react'
import { PLANNED, type AutofillPreview, type UnfilledDemand } from '@/shared/api/planned'
import type { IsoDate } from '@/shared/lib/datetime'
import { DASH, formatDayLong, formatMinutes, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout, PreviewNotice } from '@/shared/ui/callout'
import { DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { toast } from '@/shared/ui/misc'
import { Skeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { scheduleApi, scheduleKeys } from '@/entities/schedule'
import { formatBandTime, functionLabel } from '../lib/schedule-view'
import { useEditor } from './context'
import type { BaseIndex } from './batch'

const REASONS: Record<UnfilledDemand['reason'], string> = {
  no_eligible_staff: 'ninguém ativo na unidade tem esta função',
  workload_exhausted: 'quem tem a função já está no limite de horas',
  unavailable: 'quem tem a função está indisponível ou já escalado nesse horário',
}

interface ProposalLine {
  key: string
  day: IsoDate
  start: string
  text: string
}

/** Uma linha por alocação proposta ou vaga sem solução, com o turno e a função por extenso. */
function linesOf<T extends { demand_id: string }>(items: readonly T[], index: BaseIndex, describe: (item: T) => string, key: (item: T) => string): Map<IsoDate, ProposalLine[]> {
  const byDay = new Map<IsoDate, ProposalLine[]>()
  for (const item of items) {
    const found = index.demands.get(item.demand_id)
    if (!found) continue
    const line: ProposalLine = {
      key: key(item),
      day: found.band.operational_day,
      start: found.band.time_range.start,
      text: `${formatBandTime(found.band.time_range)} · ${functionLabel(found.demand)} — ${describe(item)}`,
    }
    byDay.set(line.day, [...(byDay.get(line.day) ?? []), line])
  }
  for (const lines of byDay.values()) lines.sort((a, b) => a.start.localeCompare(b.start))
  return new Map([...byDay.entries()].sort(([a], [b]) => a.localeCompare(b)))
}

function ByDay({ lines }: { lines: Map<IsoDate, ProposalLine[]> }) {
  return (
    <div className="flex flex-col gap-3">
      {[...lines.entries()].map(([day, items]) => (
        <section key={day} aria-label={formatDayLong(day)} className="flex flex-col gap-1">
          <h4 className="text-xs font-semibold text-foreground first-letter:uppercase">{formatDayLong(day)}</h4>
          <ul className="flex flex-col gap-0.5 text-sm text-muted-foreground">
            {items.map((line) => (
              <li key={line.key}>{line.text}</li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}

function Proposal({ preview, index }: { preview: AutofillPreview; index: BaseIndex }) {
  const names = new Map(preview.fairness.map((f) => [f.employee_id, f.display_name]))
  const proposed = linesOf(
    preview.operations,
    index,
    (o) => names.get(o.employee_id) ?? 'Funcionário',
    (o) => o.assignment_id,
  )
  const unfilled = linesOf(
    preview.unfilled,
    index,
    (u) => `${plural(u.missing, 'vaga', 'vagas')}: ${REASONS[u.reason]}`,
    (u) => u.demand_id,
  )
  return (
    <div className="flex flex-col gap-5">
      <section aria-label="Alocações propostas" className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold text-foreground">Alocações propostas ({preview.operations.length})</h3>
        {preview.operations.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nenhuma vaga descoberta pôde ser preenchida sem criar violação.</p>
        ) : (
          <ByDay lines={proposed} />
        )}
      </section>
      {preview.unfilled.length > 0 && (
        <section aria-label="Vagas sem solução" className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold text-foreground">Vagas que continuam descobertas ({preview.unfilled.length})</h3>
          <ByDay lines={unfilled} />
        </section>
      )}
      <section aria-label="Distribuição de horas" className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold text-foreground">Como fica a semana de cada pessoa</h3>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Funcionário</TableHead>
              <TableHead className="text-right">Com a proposta</TableHead>
              <TableHead className="text-right">Contratado</TableHead>
              <TableHead className="text-right">Fim de semana</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {preview.fairness.map((row) => (
              <TableRow key={row.employee_id}>
                <TableCell className="font-medium">{row.display_name}</TableCell>
                <TableCell className="tabular text-right">{formatMinutes(row.proposed_minutes)}</TableCell>
                <TableCell className="tabular text-right">{row.contracted_minutes === null ? DASH : formatMinutes(row.contracted_minutes)}</TableCell>
                <TableCell className="tabular text-right">{plural(row.weekend_shifts, 'turno', 'turnos')}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </section>
    </div>
  )
}

/**
 * Auto-preenchimento (Step 5 do backend): o servidor propõe alocações para as vagas
 * descobertas da escala GRAVADA. A gerente revisa e aplica — a proposta entra no lote
 * pendente e ainda precisa ser publicada.
 */
export function AutofillPanel({ onClose }: { onClose: () => void }) {
  const { unitId, editor } = useEditor()
  const { schedule_id: scheduleId, version } = editor.base.summary
  const dirty = editor.batch.length > 0
  const preview = useQuery({
    queryKey: [...scheduleKeys.detail(unitId, scheduleId), 'autofill', version],
    queryFn: () => scheduleApi.autofillPreview(unitId, scheduleId, version),
    enabled: !dirty,
    staleTime: 0,
    gcTime: 0,
    retry: false,
  })

  function applyProposal(operations: AutofillPreview['operations']) {
    editor.apply(operations)
    toast.success(`${plural(operations.length, 'alocação proposta entrou', 'alocações propostas entraram')} nas alterações pendentes. Revise e publique.`)
    onClose()
  }

  return (
    <div className="flex flex-col gap-4">
      <DialogHeader
        title="Preencher automaticamente"
        description="Proposta para as vagas descobertas: respeita função, indisponibilidade, descanso e carga; prioriza jornada fixa e usa os sob demanda como reforço."
      />
      <PreviewNotice planned={PLANNED.autofill} />
      {dirty ? (
        <Callout tone="warning" title="Publique ou descarte as alterações pendentes primeiro">
          A proposta é calculada sobre a escala gravada (versão {version}). Com alterações pendentes ela poderia conflitar com o que você
          acabou de montar.
        </Callout>
      ) : preview.isPending ? (
        <div className="flex flex-col gap-2" aria-busy="true" aria-label="Gerando proposta">
          <Skeleton className="h-5 w-48" />
          <Skeleton className="h-32 w-full" />
        </div>
      ) : preview.isError ? (
        <ErrorState error={preview.error} onRetry={() => void preview.refetch()} />
      ) : (
        <Proposal preview={preview.data} index={editor.index} />
      )}
      <DialogFooter>
        <Button variant="outline" onClick={onClose}>
          Fechar
        </Button>
        {preview.isSuccess && !dirty && (
          <Button disabled={preview.data.operations.length === 0} onClick={() => applyProposal(preview.data.operations)}>
            <Sparkles aria-hidden />
            Aplicar proposta
          </Button>
        )}
      </DialogFooter>
    </div>
  )
}
