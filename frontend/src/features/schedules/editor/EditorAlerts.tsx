import { errorMessage, isApiError } from '@/shared/api/errors'
import { plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { schedulingError } from '../lib/errors'
import { useEditor } from './context'

/**
 * Recusas do servidor que pedem uma decisão da gerente:
 * - conflito de versão (outra pessoa publicou): recarregar, reaplicando ou não o lote;
 * - alocações de desligados travando uma remoção: desalocá-las no mesmo lote;
 * - qualquer outra recusa da última alteração: desfazê-la.
 */
export function EditorAlerts() {
  const { editor } = useEditor()
  const evaluation = schedulingError(editor.evaluationError)
  const publication = schedulingError(editor.publishError)
  const conflict = [evaluation, publication].find((e) => e?.code === 'schedule_version_conflict')
  const pending = editor.batch.length

  if (conflict?.changed_neighbour_id) {
    // A escala editada não mudou; uma vizinha sim. Reenviar o mesmo lote reavalia a fronteira
    // contra a vizinha atual (ADR 4.4.0005 §Decision 3 do backend).
    return (
      <Callout tone="warning" title="A escala da semana vizinha foi alterada por outra pessoa">
        <p>
          Esta escala continua na versão {conflict.current_version}, mas a semana ao lado mudou e pode afetar descanso e
          sobreposição na virada da semana. Reavalie suas {plural(pending, 'alteração', 'alterações')} contra ela.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button size="sm" onClick={() => void editor.reload(true)}>
            Reavaliar minhas alterações
          </Button>
        </div>
      </Callout>
    )
  }

  if (conflict) {
    return (
      <Callout
        tone="warning"
        title={`A escala foi alterada por outra pessoa (versão ${conflict.expected_version} → ${conflict.current_version})`}
      >
        <p>
          Suas {plural(pending, 'alteração pendente', 'alterações pendentes')} ainda não foram publicadas. Recarregue a versão atual:
          você pode reaplicá-las sobre ela (o servidor reavalia tudo e aponta o que não couber mais) ou descartá-las.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button size="sm" onClick={() => void editor.reload(true)}>
            Recarregar e reaplicar minhas alterações
          </Button>
          <Button size="sm" variant="outline" onClick={() => void editor.reload(false)}>
            Recarregar e descartar
          </Button>
        </div>
      </Callout>
    )
  }

  if (!editor.evaluationError) return null

  if (evaluation?.code === 'inactive_allocations_in_use') {
    const ids = evaluation.assignment_ids ?? []
    return (
      <Callout tone="warning" title="A remoção está presa por alocações de funcionários desligados">
        <p>
          {plural(ids.length, 'alocação de funcionário desligado ainda ocupa', 'alocações de funcionários desligados ainda ocupam')} este
          turno. Elas não aparecem na escala, mas precisam ser desalocadas explicitamente — pode ser neste mesmo lote.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button size="sm" onClick={() => editor.unassignBeforeLast(ids)}>
            Desalocar {plural(ids.length, 'desligado', 'desligados')} e remover
          </Button>
          <Button size="sm" variant="outline" onClick={editor.undo}>
            Desfazer a remoção
          </Button>
        </div>
      </Callout>
    )
  }

  // Recusa de domínio (409/422/404 de scheduling): a última alteração não cabe na escala.
  if (isApiError(editor.evaluationError) && editor.evaluationError.type === 'scheduling_error') {
    return (
      <Callout tone="negative" title="A última alteração foi recusada">
        <p>{errorMessage(editor.evaluationError)}.</p>
        <div className="mt-3">
          <Button size="sm" variant="outline" onClick={editor.undo}>
            Desfazer a última alteração
          </Button>
        </div>
      </Callout>
    )
  }

  return (
    <Callout tone="negative" title="Não foi possível avaliar as alterações">
      <p>{errorMessage(editor.evaluationError)}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button size="sm" variant="outline" onClick={editor.retryEvaluation}>
          Tentar novamente
        </Button>
        <Button size="sm" variant="ghost" onClick={editor.undo}>
          Desfazer a última alteração
        </Button>
      </div>
    </Callout>
  )
}
