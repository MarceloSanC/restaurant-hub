import { useMutation } from '@tanstack/react-query'
import { CopyPlus, Printer, Sparkles } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '@/shared/api/errors'
import type { Employee, JobFunctionResponse, ScheduleResult, ScheduleSummary } from '@/shared/api/schema'
import { addDays, type IsoDate } from '@/shared/lib/datetime'
import { formatDayLong, formatDayShort, formatInstant, plural } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'

const capitalize = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { Dialog, DialogContent } from '@/shared/ui/dialog'
import { FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { scheduleApi, useSchedule } from '@/entities/schedule'
import { useEmployees, useJobFunctions } from '@/entities/staff'
import { useInvalidateSchedules, useOperationalClock, useScheduleChanges } from './api'
import { HoursSummary } from './components/HoursSummary'
import { AssignForm } from './editor/AssignDialog'
import { AssignmentForm } from './editor/AssignmentDialog'
import { AutofillPanel } from './editor/AutofillDialog'
import { BandForm } from './editor/BandDialog'
import { indexSchedule } from './editor/batch'
import { EditorContext, useEditor, type EditorContextValue, type EditorDialog } from './editor/context'
import { copyWeekOperations } from './editor/copy-week'
import { DayActions } from './editor/DayActions'
import { DayEditor } from './editor/DayEditor'
import { DemandForm } from './editor/DemandDialog'
import { EditorAlerts } from './editor/EditorAlerts'
import { PublishBar } from './editor/PublishBar'
import { useScheduleEditor } from './editor/useScheduleEditor'
import { ViolationsPanel } from './editor/ViolationsPanel'
import { schedulingErrorCode } from './lib/errors'
import { employeeTotals, flaggedAssignments, violationLookups } from './lib/schedule-view'

/**
 * Ação pedida numa semana que ainda não tinha escala: a escala é criada no primeiro clique e
 * a ação continua no editor. Ela vive no estado do `ScheduleWorkspace` — que continua montado
 * quando a semana vazia vira semana com escala — e chega ao editor por prop. Na URL ela se
 * perdia: o React Router 7 aplica a navegação em `startTransition` e a resposta do calendário
 * às vezes montava o editor antes.
 */
type PendingAction = { kind: 'band'; day: IsoDate } | { kind: 'copy'; day?: IsoDate }

interface WorkspaceProps {
  unitId: string
  /** Primeiro dia do período (alinhado ao início de semana do restaurante). */
  weekFirstDay: IsoDate
  /** Dias mostrados: a semana inteira, ou um dia na visão de dia. */
  days: IsoDate[]
  /** Escala que cobre o período, se já existe. */
  summary: ScheduleSummary | undefined
}

/**
 * Montagem da escala DENTRO da tela de Escala (issue #15): sem tela separada por semana.
 * Quem pode montar edita no próprio cartão do dia; trocar de semana não perde nada porque
 * o lote pendente fica como rascunho neste navegador.
 */
export function ScheduleWorkspace({ unitId, weekFirstDay, days, summary }: WorkspaceProps) {
  const employees = useEmployees(unitId, true)
  const functions = useJobFunctions()
  const [action, setAction] = useState<PendingAction | null>(null)
  if (employees.isPending || functions.isPending) return <PageSkeleton rows={5} />
  if (employees.isError) return <ErrorState error={employees.error} onRetry={() => void employees.refetch()} />
  if (functions.isError) return <ErrorState error={functions.error} onRetry={() => void functions.refetch()} />
  if (!summary) return <EmptyWeek unitId={unitId} weekFirstDay={weekFirstDay} days={days} onCreated={setAction} />
  return (
    <LoadedWeek
      unitId={unitId}
      scheduleId={summary.schedule_id}
      days={days}
      employees={employees.data}
      functions={functions.data}
      initialAction={action}
      onActionConsumed={() => setAction(null)}
    />
  )
}

/** Semana sem escala: os mesmos cartões; o primeiro clique cria a escala e segue a ação. */
interface EmptyWeekProps {
  unitId: string
  weekFirstDay: IsoDate
  days: IsoDate[]
  onCreated: (action: PendingAction) => void
}

function EmptyWeek({ unitId, weekFirstDay, days, onCreated }: EmptyWeekProps) {
  const clock = useOperationalClock()
  const invalidate = useInvalidateSchedules()
  // A ação é registrada ANTES de o calendário recarregar: o editor monta quando o
  // calendário devolve a escala nova e a encontra no estado do pai.
  const create = useMutation({
    mutationFn: (action: PendingAction) => scheduleApi.create(unitId, { first_day: weekFirstDay }).then(() => action),
    onSuccess: async (action) => {
      onCreated(action)
      await invalidate(unitId)
    },
    // Período ocupado: o calendário na tela está velho (ou a semana cruza uma escala antiga).
    onError: () => void invalidate(unitId),
  })
  const createError =
    schedulingErrorCode(create.error) === 'schedule_period_taken'
      ? 'Parte desta semana já está numa escala existente (criada com outro início de semana, ou por outra pessoa agora). A tela foi atualizada; edite pelos dias que já têm escala.'
      : create.error
        ? errorMessage(create.error)
        : null

  const start = (action: PendingAction) => create.mutate(action)

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">Esta semana ainda não tem escala. Comece por um turno ou copie a semana anterior.</p>
        <Button variant="outline" pending={create.isPending} onClick={() => start({ kind: 'copy' })}>
          <CopyPlus aria-hidden />
          Copiar semana anterior
        </Button>
      </div>
      <FormError message={createError} />
      <DayGrid days={days}>
        {(day) => (
          <section
            key={day}
            aria-label={formatDayLong(day)}
            className={cn('flex flex-col gap-3 rounded-lg border border-border bg-card p-3 shadow-xs', day === clock.today && 'border-accent')}
          >
            <header className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-foreground capitalize">{formatDayShort(day)}</h3>
              {day === clock.today && <Badge variant="accent">Hoje</Badge>}
            </header>
            <p className="text-xs text-muted-foreground">Sem turno.</p>
            <DayActions
              day={day}
              disabled={create.isPending}
              onAdd={() => start({ kind: 'band', day })}
              onCopy={() => start({ kind: 'copy', day })}
            />
          </section>
        )}
      </DayGrid>
    </div>
  )
}

function DayGrid({ days, children }: { days: IsoDate[]; children: (day: IsoDate) => React.ReactNode }) {
  // Semana: cartões estreitos de largura máxima fixa; em tela larga os sete dias cabem numa linha.
  return (
    // O número de colunas sai da largura MÍNIMA (13rem); cada cartão para em 18rem.
    <div
      className={cn(
        'grid items-start gap-3',
        days.length > 1 ? 'grid-cols-[repeat(auto-fill,minmax(13.25rem,1fr))] *:max-w-72' : 'max-w-xl grid-cols-1',
      )}
    >
      {days.map(children)}
    </div>
  )
}

interface LoadedProps {
  unitId: string
  scheduleId: string
  days: IsoDate[]
  employees: Employee[]
  functions: JobFunctionResponse[]
  initialAction: PendingAction | null
  onActionConsumed: () => void
}

function LoadedWeek({ scheduleId, ...props }: LoadedProps) {
  const schedule = useSchedule(props.unitId, scheduleId)
  if (schedule.isPending) return <PageSkeleton rows={5} />
  if (schedule.isError) return <ErrorState error={schedule.error} onRetry={() => void schedule.refetch()} />
  return <Editor key={scheduleId} base={schedule.data} {...props} />
}

type EditorProps = Omit<LoadedProps, 'scheduleId'> & { base: ScheduleResult }

function Editor({ unitId, base, days, employees, functions, initialAction, onActionConsumed }: EditorProps) {
  const clock = useOperationalClock()
  const [dialog, setDialog] = useState<EditorDialog | null>(() =>
    initialAction?.kind === 'band' ? { kind: 'band', day: initialAction.day } : null,
  )
  const editor = useScheduleEditor(unitId, base, {
    onPublished: (result) => toast.success(`Escala publicada — agora na versão ${result.summary.version}`),
  })
  const activeIds = new Set(employees.filter((e) => e.active).map((e) => e.id))
  // Trilha de publicações: rota só do mock (pedido #16 ao backend); no modo live some.
  const lastChange = useScheduleChanges(unitId, base.summary.schedule_id).data?.[0]

  // Sem `day`: a semana inteira. Com `day`: só esse dia, a partir do mesmo dia da semana anterior.
  const copy = useMutation({
    mutationFn: async (day?: IsoDate) => {
      const from = day ? addDays(day, -7) : addDays(base.summary.first_day, -7)
      const calendar = await scheduleApi.calendar(unitId, from, day ? from : addDays(from, 6))
      const previous = calendar.schedules.find((s) => s.first_day <= from && s.last_day >= from)
      return previous ? scheduleApi.get(unitId, previous.schedule_id) : null
    },
    onSuccess: (previous, day) => {
      const source = day ? previous?.bands.filter((b) => b.operational_day === addDays(day, -7)) : previous?.bands
      if (!previous || !source || source.length === 0) {
        toast.info(
          day ? `${capitalize(formatDayShort(addDays(day, -7)))} não tem turnos para copiar.` : 'A semana anterior não tem turnos para copiar.',
        )
        return
      }
      const result = copyWeekOperations(previous, editor.current, activeIds, day)
      if (result.operations.length === 0) {
        toast.info(
          day
            ? `Nada a copiar: ${formatDayShort(day)} já tem os mesmos turnos.`
            : result.outsideBands > 0
            ? 'Nada a copiar: os turnos da semana anterior caem fora do período desta escala (o início de semana mudou).'
            : 'Nada a copiar: esta semana já tem os mesmos turnos da semana anterior.',
        )
        return
      }
      editor.apply(result.operations)
      const skipped = [
        result.skippedBands > 0 && `${plural(result.skippedBands, 'turno já existia', 'turnos já existiam')}`,
        result.outsideBands > 0 && `${plural(result.outsideBands, 'turno cai', 'turnos caem')} fora do período desta escala`,
        result.skippedPeople > 0 && `${plural(result.skippedPeople, 'pessoa', 'pessoas')} fora da equipe ativa da unidade`,
        result.skippedDemands > 0 && `${plural(result.skippedDemands, 'função saiu', 'funções saíram')} do catálogo`,
      ].filter(Boolean)
      const what = day ? `${capitalize(formatDayShort(addDays(day, -7)))} copiado` : 'Semana anterior copiada'
      toast.success(`${what}: ${plural(result.bands, 'turno', 'turnos')} e ${plural(result.people, 'pessoa', 'pessoas')}. Confira e publique.`, {
        description: skipped.length > 0 ? `Ficou de fora: ${skipped.join('; ')}.` : undefined,
      })
    },
  })

  // Ação pedida antes de a escala existir: o diálogo de turno já nasceu aberto (estado
  // inicial); a cópia dispara aqui, uma vez só (o ref segura o efeito duplo do StrictMode).
  const consumed = useRef(false)
  useEffect(() => {
    if (consumed.current || !initialAction) return
    consumed.current = true
    if (initialAction.kind === 'copy') copy.mutate(initialAction.day, { onError: (error) => toast.error(errorMessage(error)) })
    onActionConsumed()
    // Só no primeiro render: a ação é consumida uma vez.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const context: EditorContextValue = {
    unitId,
    editor,
    dayCutoff: clock.calendar.day_cutoff,
    employees,
    functions,
    lookups: violationLookups(editor.current.bands, employees),
    flagged: flaggedAssignments(editor.current.violations),
    totals: employeeTotals(editor.current.bands),
    open: setDialog,
    copyDay: (day) => copy.mutate(day, { onError: (error) => toast.error(errorMessage(error)) }),
    copyingDay: copy.isPending ? (copy.variables ?? null) : null,
  }
  const hasBands = editor.current.bands.length > 0
  const hasPeople = editor.current.bands.some((b) => b.demands.some((d) => d.assignments.length > 0))
  const week = days.length > 1

  return (
    <EditorContext value={context}>
      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-3 xl:flex-row xl:items-start xl:justify-between">
          <p className="max-w-3xl text-sm text-muted-foreground">
            Versão {base.summary.version}.
            {lastChange &&
              ` ${lastChange.operations === 0 ? 'Criada' : 'Última publicação'} por ${lastChange.author_email ?? 'alguém da equipe'} em ${formatInstant(lastChange.at)}.`}{' '}
            As alterações ficam pendentes até você publicar; o rascunho fica salvo neste navegador enquanto você troca de semana.
          </p>
          <div className="flex shrink-0 flex-wrap gap-2">
            <ConfirmDialog
              trigger={
                <Button variant="outline" pending={copy.isPending}>
                  <CopyPlus aria-hidden />
                  Copiar semana anterior
                </Button>
              }
              title="Copiar a semana anterior?"
              description={
                hasBands
                  ? 'Esta semana já tem turnos. A cópia acrescenta os turnos da semana anterior que faltam (mesmo dia da semana e horário), com as funções e as pessoas. Nada é publicado até você conferir.'
                  : 'Os turnos da semana anterior entram nesta semana no mesmo dia da semana e horário, com as funções e as pessoas. Nada é publicado até você conferir.'
              }
              confirmLabel="Copiar semana anterior"
              onConfirm={() => copy.mutateAsync(undefined)}
            />
            <Button variant="outline" onClick={() => setDialog({ kind: 'autofill' })}>
              <Sparkles aria-hidden />
              Preencher automaticamente
            </Button>
            <Button asChild variant="outline">
              <Link to={`/u/${unitId}/escala/${base.summary.schedule_id}/imprimir`}>
                <Printer aria-hidden />
                Imprimir
              </Link>
            </Button>
          </div>
        </div>

        {editor.staleDraft !== null && (
          <Callout
            tone="warning"
            title="Seu rascunho desta semana foi descartado"
            action={
              <Button variant="outline" size="sm" onClick={editor.dismissStaleDraft}>
                Entendi
              </Button>
            }
          >
            A escala foi publicada por outra pessoa depois que você começou (seu rascunho era da versão {editor.staleDraft}; a escala
            está na versão {base.summary.version}). Confira a versão nova antes de refazer as alterações.
          </Callout>
        )}

        {editor.restoredDraft && editor.batch.length > 0 && (
          <Callout tone="info" title="Rascunho recuperado">
            {plural(editor.batch.length, 'alteração pendente', 'alterações pendentes')} desta semana, guardadas neste navegador. Publique
            para valer, ou descarte.
          </Callout>
        )}

        <EditorAlerts />

        <ViolationsPanel />

        <DayGrid days={days}>{(day) => <DayEditor key={day} day={day} today={day === clock.today} />}</DayGrid>

        {week && hasPeople && (
          <section aria-labelledby="hours-title" className="flex flex-col gap-2 rounded-lg border border-border bg-card p-4">
            <h2 id="hours-title" className="text-sm font-semibold">
              Horas na semana
            </h2>
            <HoursSummary bands={editor.current.bands} employees={employees} />
          </section>
        )}

        <PublishBar />
        <EditorDialogs dialog={dialog} onClose={() => setDialog(null)} />
      </div>
    </EditorContext>
  )
}

/** O diálogo aberto, resolvido contra o estado RESULTANTE (o alvo pode ter nascido no lote). */
function EditorDialogs({ dialog, onClose }: { dialog: EditorDialog | null; onClose: () => void }) {
  const { editor } = useEditor()
  const index = indexSchedule(editor.current)
  let body: React.ReactNode = null
  let size: 'sm' | 'md' | 'lg' = 'md'

  if (dialog?.kind === 'band') {
    body = <BandForm day={dialog.day} band={dialog.bandId ? index.bands.get(dialog.bandId) : undefined} onClose={onClose} />
    size = 'sm'
  } else if (dialog?.kind === 'demand') {
    const band = index.bands.get(dialog.bandId)
    if (band) body = <DemandForm band={band} onClose={onClose} />
    size = 'sm'
  } else if (dialog?.kind === 'assign') {
    const found = index.demands.get(dialog.demandId)
    if (found) body = <AssignForm band={found.band} demand={found.demand} onClose={onClose} />
  } else if (dialog?.kind === 'assignment') {
    const found = index.assignments.get(dialog.assignmentId)
    if (found) body = <AssignmentForm {...found} onClose={onClose} />
    size = 'sm'
  } else if (dialog?.kind === 'autofill') {
    body = <AutofillPanel onClose={onClose} />
    size = 'lg'
  }

  return (
    <Dialog open={body !== null} onOpenChange={(open) => !open && onClose()}>
      {body !== null && <DialogContent size={size}>{body}</DialogContent>}
    </Dialog>
  )
}
