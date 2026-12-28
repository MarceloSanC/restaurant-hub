import { ArrowLeft, Printer } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { formatDateRange, formatDayShort, formatMinutes } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSchedule } from '@/entities/schedule'
import { useCurrentUnit } from '@/entities/workspace'
import { bandsOfDay, coverageOf, daysOf, employeeWeeks } from './lib/schedule-view'

/**
 * Folha de impressão da escala: funcionários × dias, com horário e função. Tudo fora da
 * folha leva `data-print-hide` (o CSS de impressão esconde o shell e os controles).
 * Desligados não aparecem — a leitura do servidor já os reconcilia. É a entrega da Stage 4.7
 * do backend (ADR 4.7.0001 de lá): a "imagem" da escala é esta folha, em papel ou PDF.
 */
export function SchedulePrintPage() {
  const { unitId, scheduleId } = useParams()
  const { unit } = useCurrentUnit()
  const schedule = useSchedule(unitId, scheduleId)
  const data = schedule.data
  const back = data ? `/u/${unitId}/escala?view=week&date=${data.summary.first_day}` : `/u/${unitId}/escala`
  const period = data ? formatDateRange(data.summary.first_day, data.summary.last_day) : ''

  return (
    <Page>
      <div data-print-hide className="flex flex-col gap-6">
        <PageHeader
          title="Imprimir escala"
          description="A folha abaixo é o que sai na impressão: a unidade inteira, sem funcionários desligados."
          eyebrow={
            <Button asChild variant="link" size="sm">
              <Link to={back}>
                <ArrowLeft aria-hidden />
                Voltar à escala
              </Link>
            </Button>
          }
          actions={
            data && data.bands.length > 0 ? (
              <Button onClick={() => window.print()}>
                <Printer aria-hidden />
                Imprimir
              </Button>
            ) : undefined
          }
        />
        <Callout tone="info" title="Para enviar no grupo da equipe">
          Clique em Imprimir e escolha “Salvar como PDF” como destino. A folha sai em A4 deitado.
        </Callout>
      </div>

      {schedule.isPending ? (
        <PageSkeleton rows={6} />
      ) : schedule.isError ? (
        <ErrorState error={schedule.error} onRetry={() => void schedule.refetch()} />
      ) : schedule.data.bands.length === 0 ? (
        <EmptyState title="Não há o que imprimir">Esta escala ainda não tem turnos.</EmptyState>
      ) : (
        <PrintSheet
          unitName={unit?.name ?? 'Unidade'}
          period={period}
          version={schedule.data.summary.version}
          days={daysOf(schedule.data.summary.first_day, schedule.data.summary.last_day)}
          bands={schedule.data.bands}
        />
      )}
    </Page>
  )
}

function PrintSheet({
  unitName,
  period,
  version,
  days,
  bands,
}: {
  unitName: string
  period: string
  version: number
  days: string[]
  bands: Parameters<typeof employeeWeeks>[0]
}) {
  const weeks = employeeWeeks(bands)
  return (
    <section
      aria-label="Folha de impressão"
      data-print-page="schedule"
      className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4 print:rounded-none print:border-0 print:p-0"
    >
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold text-foreground">Escala — {unitName}</h2>
        <p className="tabular text-sm text-muted-foreground">
          {period} · versão {version}
        </p>
      </header>
      <div className="w-full overflow-x-auto print:overflow-visible">
        <table className="w-full border-collapse text-xs">
          <thead>
            <tr>
              <th scope="col" className="border border-border px-2 py-1.5 text-left font-semibold">
                Funcionário
              </th>
              {days.map((day) => (
                <th key={day} scope="col" className="border border-border px-2 py-1.5 text-left font-semibold capitalize">
                  {formatDayShort(day)}
                </th>
              ))}
              <th scope="col" className="border border-border px-2 py-1.5 text-right font-semibold">
                Total
              </th>
            </tr>
          </thead>
          <tbody>
            {weeks.map((week) => (
              <tr key={week.employee_id} className="break-inside-avoid">
                <th scope="row" className="border border-border px-2 py-1.5 text-left font-medium whitespace-nowrap print:whitespace-normal">
                  {week.display_name}
                </th>
                {days.map((day) => {
                  const shifts = week.byDay.get(day) ?? []
                  return (
                    <td key={day} className="border border-border px-2 py-1.5 align-top">
                      {shifts.length === 0 && <span className="text-muted-foreground">Folga</span>}
                      {shifts.map((shift) => (
                        <div key={shift.assignment_id} className="flex flex-col">
                          <span className="tabular font-medium whitespace-nowrap">{shift.time}</span>
                          <span className="text-muted-foreground">{shift.functionName}</span>
                        </div>
                      ))}
                    </td>
                  )
                })}
                <td className="tabular border border-border px-2 py-1.5 text-right whitespace-nowrap">{formatMinutes(week.minutes)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row" className="border border-border px-2 py-1.5 text-left font-medium">
                Vagas em aberto
              </th>
              {days.map((day) => {
                const coverage = coverageOf(bandsOfDay(bands, day))
                return (
                  <td key={day} className="tabular border border-border px-2 py-1.5">
                    {coverage.demanded - coverage.filled}
                  </td>
                )
              })}
              <td className="border border-border" />
            </tr>
          </tfoot>
        </table>
      </div>
    </section>
  )
}
