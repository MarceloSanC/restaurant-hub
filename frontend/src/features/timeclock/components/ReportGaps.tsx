import { Link } from 'react-router-dom'
import type { AttendanceReport } from '@/shared/api/schema'
import { addDays, today } from '@/shared/lib/datetime'
import { formatInstant, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'

/** O que falta para o relatório fechar: até quando o relógio foi lido e quem ainda não se sabe quem é. */
export function ReportGaps({
  report,
  unlinkedEmployees,
  peopleHref,
}: {
  report: AttendanceReport
  /** Funcionários com linha no período e sem ligação com o relógio. */
  unlinkedEmployees: number
  /** Tela de ligação, para quem pode ligar. */
  peopleHref?: string
}) {
  const { covered_until: coveredUntil, sources, unidentified } = report
  const neverRead = sources.filter((source) => source.last_sync_at === null)
  const pastDays = report.first_day <= addDays(today(), -1)
  const texts = [
    unidentified.people > 0 &&
      `${plural(unidentified.people, 'pessoa marcou', 'pessoas marcaram')} o ponto neste período (${plural(unidentified.punches, 'marcação', 'marcações')}) e não se sabe quem é na equipe.`,
    unlinkedEmployees > 0 &&
      `${plural(unlinkedEmployees, 'funcionário escalado não tem', 'funcionários escalados não têm')} ligação com o relógio, e os turnos ficam pendentes em vez de virar falta.`,
  ].filter((text) => text !== false)

  return (
    <>
      {pastDays && coveredUntil === null && sources.length > 0 && (
        <Callout tone="warning" title="Não se sabe até quando há marcações">
          {neverRead.length > 0
            ? `Falta ler ${neverRead.map((source) => source.name).join(', ')}. `
            : 'O relógio não informou até quando mandou as marcações. '}
          Enquanto isso, nenhum turno aparece como falta. Sincronize de novo; se continuar assim, avise o suporte do Restaurant Hub.
        </Callout>
      )}
      {sources.length === 0 && (
        <Callout tone="warning" title="O relógio desta unidade não está mais configurado">
          As marcações antigas continuam aqui, mas não chegam novas. Para ligar o relógio de novo, fale com o suporte do Restaurant Hub.
        </Callout>
      )}
      {texts.length > 0 && (
        <Callout
          tone="warning"
          title="Falta ligar pessoas do relógio à equipe"
          action={
            peopleHref && (
              <Button asChild variant="outline" size="sm">
                <Link to={peopleHref}>Ligar pessoas</Link>
              </Button>
            )
          }
        >
          {texts.join(' ')}
        </Callout>
      )}
      {coveredUntil !== null && (
        <p className="text-sm text-muted-foreground">Marcações do relógio até {formatInstant(coveredUntil)}. Turno que termina depois fica pendente.</p>
      )}
    </>
  )
}
