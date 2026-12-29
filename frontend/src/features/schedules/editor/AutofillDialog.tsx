import { useQuery } from '@tanstack/react-query'
import { Sparkles } from 'lucide-react'
import type { ReactNode } from 'react'
import { MAX_BATCH_OPERATIONS, type AutofillImpediment, type AutofillPreview, type PolicyKind, type UnfilledDemand } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import { DASH, formatDayLong, formatMinutes, formatNumber, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { toast } from '@/shared/ui/misc'
import { Skeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { scheduleApi, scheduleKeys } from '@/entities/schedule'
import { schedulingErrorCode } from '../lib/errors'
import { formatBandTime, functionLabel } from '../lib/schedule-view'
import { useEditor } from './context'
import type { BaseIndex } from './batch'

/** O que cada validação diz de quem não cobre a vaga, em continuação ao nome da pessoa. */
const IMPEDIMENTS: Record<PolicyKind, string> = {
  overlap: 'já está em outro turno nesse horário',
  unavailability: 'está indisponível',
  rest_between_shifts: 'ficaria sem o descanso mínimo entre jornadas',
  daily_cap: 'passaria do teto de horas do dia',
  weekly_cap: 'passaria do teto de horas da semana',
  workload: 'passaria da carga contratada',
  function_mismatch: 'não tem a função no cadastro',
  over_coverage: 'ficaria além da quantidade pedida',
  break_divergence: 'ficaria com intervalo diferente do turno',
}

function describeImpediment({ already_in_band: inBand, policies }: AutofillImpediment): string {
  return inBand ? 'já está em outra função deste turno' : policies.map((policy) => IMPEDIMENTS[policy]).join('; ')
}

function describeReason({ reason, impediments }: UnfilledDemand): string {
  if (reason === 'no_active_holder') return 'ninguém ativo na unidade tem esta função'
  // Sem impedimento a contar, todos os que têm a função já estão nesta vaga.
  return impediments.length === 0 ? 'todos os que têm a função já estão neste turno' : 'quem tem a função não pode cobrir este turno'
}

interface ProposalLine {
  key: string
  day: IsoDate
  start: string
  text: string
  detail?: ReactNode
}

/** Uma linha por alocação proposta ou vaga sem solução, com o turno e a função por extenso. */
function linesOf<T extends { demand_id: string }>(
  items: readonly T[],
  index: BaseIndex,
  describe: (item: T) => string,
  key: (item: T) => string,
  detail?: (item: T) => ReactNode,
): Map<IsoDate, ProposalLine[]> {
  const byDay = new Map<IsoDate, ProposalLine[]>()
  for (const item of items) {
    const found = index.demands.get(item.demand_id)
    if (!found) continue
    const line: ProposalLine = {
      key: key(item),
      day: found.band.operational_day,
      start: found.band.start,
      text: `${formatBandTime(found.band)} · ${functionLabel(found.demand)} — ${describe(item)}`,
      detail: detail?.(item),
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
              <li key={line.key}>
                {line.text}
                {line.detail}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}

/** Quem tem a função e o que impede cada um — recolhido, para a lista de vagas continuar curta. */
function Impediments({ impediments, names }: { impediments: AutofillImpediment[]; names: Map<string, string> }) {
  if (impediments.length === 0) return null
  return (
    <details>
      <summary className="w-fit cursor-pointer rounded-sm py-1 text-xs font-medium text-foreground underline-offset-4 outline-hidden hover:underline focus-visible:ring-2 focus-visible:ring-ring">
        Ver o motivo de {plural(impediments.length, 'pessoa', 'pessoas')}
      </summary>
      <ul className="flex flex-col gap-0.5 border-l border-border pb-1 pl-3 text-xs">
        {impediments.map((impediment) => (
          <li key={impediment.employee_id}>
            <span className="font-medium text-foreground">{names.get(impediment.employee_id) ?? 'Funcionário'}</span>{' '}
            {describeImpediment(impediment)}
          </li>
        ))}
      </ul>
    </details>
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
    (u) => `${plural(u.missing, 'vaga', 'vagas')}: ${describeReason(u)}`,
    (u) => u.demand_id,
    (u) => <Impediments impediments={u.impediments} names={names} />,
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
          <h3 className="text-sm font-semibold text-foreground">
            Vagas que continuam descobertas ({preview.unfilled.reduce((total, u) => total + u.missing, 0)})
          </h3>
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
 * Auto-preenchimento (Stage 5.2 do backend): o servidor propõe alocações para as vagas
 * descobertas da escala GRAVADA. A gerente revisa e aplica: as operações entram no lote
 * pendente como vieram e vão ao servidor na publicação (ADR 5.2.0001 do backend).
 *
 * Um lote leva até 500 operações. Proposta maior entra em partes: as primeiras agora e, depois de
 * publicá-las, uma proposta nova para o que falta, calculada sobre a versão publicada.
 */
export function AutofillPanel({ onClose }: { onClose: () => void }) {
  const { unitId, editor } = useEditor()
  const { schedule_id: scheduleId, version } = editor.base.summary
  const dirty = editor.batch.length > 0
  const preview = useQuery({
    queryKey: scheduleKeys.autofill(unitId, scheduleId, version),
    queryFn: () => scheduleApi.autofillPreview(unitId, scheduleId, version),
    enabled: !dirty,
    staleTime: 0,
    gcTime: 0,
    retry: false,
  })

  const proposed = preview.data?.operations ?? []
  const batch = proposed.slice(0, MAX_BATCH_OPERATIONS)
  const later = proposed.length - batch.length

  function applyProposal() {
    editor.apply(batch)
    toast.success(`${plural(batch.length, 'alocação proposta entrou', 'alocações propostas entraram')} nas alterações pendentes. Revise e publique.`)
    onClose()
  }

  return (
    <div className="flex flex-col gap-4">
      <DialogHeader
        title="Preencher automaticamente"
        description="Proposta para as vagas descobertas: só entra quem tem a função e não viola nenhuma validação ligada. Prioriza jornada fixa e usa os sob demanda como reforço."
      />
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
      ) : schedulingErrorCode(preview.error) === 'schedule_version_conflict' ? (
        <Callout tone="warning" title="A escala foi alterada por outra pessoa">
          <p>A proposta precisa partir da versão atual. Recarregue a escala para gerar outra.</p>
          <Button size="sm" className="mt-3" onClick={() => void editor.reload(false)}>
            Recarregar a escala
          </Button>
        </Callout>
      ) : preview.isError ? (
        <ErrorState error={preview.error} onRetry={() => void preview.refetch()} />
      ) : (
        <>
          {later > 0 && (
            <Callout tone="info" title={`Esta proposta entra em partes: ${plural(batch.length, 'alocação', 'alocações')} por vez`}>
              Aplique e publique as {formatNumber(batch.length)} primeiras. Depois abra “Preencher automaticamente” de novo para
              receber uma proposta para as {formatNumber(later)} restantes.
            </Callout>
          )}
          <Proposal preview={preview.data} index={editor.index} />
        </>
      )}
      <DialogFooter>
        <Button variant="outline" onClick={onClose}>
          Fechar
        </Button>
        {preview.isSuccess && !dirty && (
          <Button disabled={batch.length === 0} onClick={applyProposal}>
            <Sparkles aria-hidden />
            {later > 0 ? `Aplicar as ${formatNumber(batch.length)} primeiras` : 'Aplicar proposta'}
          </Button>
        )}
      </DialogFooter>
    </div>
  )
}
