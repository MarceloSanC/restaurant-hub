import { ArrowLeft, History, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { PLANNED, type ScheduleResult } from '@/shared/api/planned'
import type { Employee, JobFunctionResponse } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import { formatDateRange, formatDayShort } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout, PreviewBadge, PreviewNotice } from '@/shared/ui/callout'
import { Dialog, DialogContent, SheetContent } from '@/shared/ui/dialog'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/shared/ui/tabs'
import { useSchedule } from '@/entities/schedule'
import { useSession } from '@/entities/session'
import { useEmployees, useJobFunctions } from '@/entities/staff'
import { useOperationalClock } from './api'
import { AssignForm } from './editor/AssignDialog'
import { AssignmentForm } from './editor/AssignmentDialog'
import { AutofillPanel } from './editor/AutofillDialog'
import { BandForm } from './editor/BandDialog'
import { indexSchedule } from './editor/batch'
import { EditorContext, useEditor, type EditorContextValue, type EditorDialog } from './editor/context'
import { DayEditor } from './editor/DayEditor'
import { DemandForm } from './editor/DemandDialog'
import { EditorAlerts } from './editor/EditorAlerts'
import { PastSchedulesPanel } from './editor/PastSchedulesSheet'
import { PublishBar } from './editor/PublishBar'
import { UnsavedChangesGuard } from './editor/UnsavedChangesGuard'
import { useScheduleEditor } from './editor/useScheduleEditor'
import { ViolationsPanel } from './editor/ViolationsPanel'
import { bandsOfDay, coverageOf, daysOf, employeeTotals, flaggedAssignments, violationLookups } from './lib/schedule-view'

const WEEK = 'semana'

/**
 * Editor da escala. As mudanças ficam num LOTE pendente sobre a versão carregada; cada
 * uma é reavaliada ao vivo pelo servidor e a tela desenha o estado que ele devolve.
 * Publicar envia o lote inteiro — salvar = publicar, não há rascunho no servidor.
 */
export function ScheduleEditorPage() {
  const { unitId, scheduleId } = useParams()
  const { can } = useSession()
  const schedule = useSchedule(unitId, scheduleId)
  const employees = useEmployees(unitId, true)
  const functions = useJobFunctions()
  const back = `/u/${unitId}/escalas/${scheduleId}`
  const title = schedule.data ? `Editar escala de ${formatDateRange(schedule.data.summary.first_day, schedule.data.summary.last_day)}` : 'Editar escala'

  const frame = (children: React.ReactNode) => (
    <Page>
      <PreviewNotice planned={PLANNED.schedules} />
      <PageHeader
        title={title}
        eyebrow={
          <div className="flex flex-wrap items-center gap-3">
            <Button asChild variant="link" size="sm">
              <Link to={back}>
                <ArrowLeft aria-hidden />
                Ver a escala
              </Link>
            </Button>
            <PreviewBadge planned={PLANNED.schedules} />
          </div>
        }
      />
      {children}
    </Page>
  )

  if (schedule.isPending) return frame(<PageSkeleton rows={6} />)
  if (schedule.isError) return frame(<ErrorState error={schedule.error} onRetry={() => void schedule.refetch()} />)
  if (!can('manage_schedule')) {
    return frame(
      <Callout
        tone="warning"
        title="Seu papel só consulta a escala"
        action={
          <Button asChild variant="outline" size="sm">
            <Link to={back}>Abrir a escala</Link>
          </Button>
        }
      >
        Montar e publicar a escala é com o dono ou a gerência da unidade.
      </Callout>,
    )
  }
  if (employees.isPending || functions.isPending) return frame(<PageSkeleton rows={6} />)
  if (employees.isError) return frame(<ErrorState error={employees.error} onRetry={() => void employees.refetch()} />)
  if (functions.isError) return frame(<ErrorState error={functions.error} onRetry={() => void functions.refetch()} />)

  return (
    <Editor
      key={schedule.data.summary.schedule_id}
      unitId={unitId ?? ''}
      base={schedule.data}
      employees={employees.data}
      functions={functions.data}
      title={title}
      back={back}
    />
  )
}

interface EditorProps {
  unitId: string
  base: ScheduleResult
  employees: Employee[]
  functions: JobFunctionResponse[]
  title: string
  back: string
}

function Editor({ unitId, base, employees, functions, title, back }: EditorProps) {
  const clock = useOperationalClock()
  const [dialog, setDialog] = useState<EditorDialog | null>(null)
  const [searchParams, setSearchParams] = useSearchParams()
  const editor = useScheduleEditor(unitId, base, {
    onPublished: (result) => toast.success(`Escala publicada — agora na versão ${result.summary.version}`),
  })

  const days = daysOf(base.summary.first_day, base.summary.last_day)
  const requested = searchParams.get('dia')
  const fallbackDay = days.includes(clock.today) ? clock.today : (days[0] as IsoDate)
  const selected = requested === WEEK || (requested && days.includes(requested)) ? requested : fallbackDay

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
  }
  const close = () => setDialog(null)

  return (
    <EditorContext value={context}>
      <Page>
        <PreviewNotice planned={PLANNED.schedules} />
        <PageHeader
          title={title}
          eyebrow={
            <div className="flex flex-wrap items-center gap-3">
              <Button asChild variant="link" size="sm">
                <Link to={back}>
                  <ArrowLeft aria-hidden />
                  Ver a escala
                </Link>
              </Button>
              <PreviewBadge planned={PLANNED.schedules} />
            </div>
          }
          description={`Versão ${base.summary.version}. As alterações ficam pendentes nesta tela até você publicar — aí a escala nova passa a valer.`}
          actions={
            <>
              <Button variant="outline" onClick={() => setDialog({ kind: 'past' })}>
                <History aria-hidden />
                Escalas anteriores
              </Button>
              <Button variant="outline" onClick={() => setDialog({ kind: 'autofill' })}>
                <Sparkles aria-hidden />
                Preencher automaticamente
              </Button>
            </>
          }
        />

        <EditorAlerts />

        <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_23rem]">
          <Tabs value={selected} onValueChange={(value) => setSearchParams({ dia: value }, { replace: true })} className="min-w-0">
            <TabsList aria-label="Dia da escala" className="h-auto w-full justify-start">
              {days.map((day) => {
                const coverage = coverageOf(bandsOfDay(editor.current.bands, day))
                return (
                  <TabsTrigger key={day} value={day} className="h-auto flex-col gap-0 px-3 py-1">
                    <span className="capitalize">{formatDayShort(day)}</span>
                    <span className="tabular text-[0.7rem] font-normal text-muted-foreground">
                      {coverage.demanded === 0 ? '—' : `${coverage.filled}/${coverage.demanded}`}
                    </span>
                  </TabsTrigger>
                )
              })}
              <TabsTrigger value={WEEK} className="h-auto self-stretch px-3 py-1">
                Semana
              </TabsTrigger>
            </TabsList>
            {days.map((day) => (
              <TabsContent key={day} value={day}>
                <DayEditor day={day} />
              </TabsContent>
            ))}
            <TabsContent value={WEEK}>
              <div className="grid grid-cols-1 gap-6 2xl:grid-cols-2">
                {days.map((day) => (
                  <DayEditor key={day} day={day} />
                ))}
              </div>
            </TabsContent>
          </Tabs>
          <div className="xl:sticky xl:top-4">
            <ViolationsPanel />
          </div>
        </div>

        <PublishBar />
        <UnsavedChangesGuard pending={editor.batch.length} />
        <EditorDialogs dialog={dialog} onClose={close} />
      </Page>
    </EditorContext>
  )
}

/** O diálogo aberto, resolvido contra o estado RESULTANTE (o alvo pode ter nascido no lote). */
function EditorDialogs({ dialog, onClose }: { dialog: EditorDialog | null; onClose: () => void }) {
  const { editor } = useEditor()
  const index = indexSchedule(editor.current)
  const sheet = dialog?.kind === 'past'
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
  } else if (dialog?.kind === 'past') {
    body = <PastSchedulesPanel />
  }

  return (
    <Dialog open={body !== null} onOpenChange={(open) => !open && onClose()}>
      {body !== null && (sheet ? <SheetContent>{body}</SheetContent> : <DialogContent size={size}>{body}</DialogContent>)}
    </Dialog>
  )
}
