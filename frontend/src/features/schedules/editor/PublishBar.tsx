import { Loader2, Send, Undo2 } from 'lucide-react'
import { errorMessage } from '@/shared/api/errors'
import { plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { FormError } from '@/shared/ui/field'
import { schedulingError } from '../lib/errors'
import { describeBatch, summarizeBatch } from './batch'
import { useEditor } from './context'

/** Mensagem de uma publicação recusada (o conflito de versão tem aviso próprio no topo). */
function publishErrorMessage(error: unknown): string | null {
  if (!error) return null
  const refusal = schedulingError(error)
  if (refusal?.code === 'schedule_version_conflict') return null
  const count = refusal?.violations?.length ?? 0
  if (refusal?.code === 'blocking_violations') {
    return `O servidor recusou a publicação: ${plural(count, 'bloqueio introduzido', 'bloqueios introduzidos')} por estas alterações. O painel foi atualizado.`
  }
  if (refusal?.code === 'unacknowledged_violations') {
    return `O servidor recusou a publicação: ${plural(count, 'aviso', 'avisos')} sem aceite (a medida pode ter mudado). Revise o painel e aceite de novo.`
  }
  return errorMessage(error)
}

/**
 * Barra de publicação, fixa no rodapé: quantas alterações estão pendentes, por que ainda
 * não dá para publicar e as ações do lote. Salvar = publicar — não há rascunho no servidor.
 */
export function PublishBar() {
  const { editor } = useEditor()
  const summary = summarizeBatch(editor.batch)
  const dirty = summary.total > 0
  return (
    <div
      role="region"
      aria-label="Publicação"
      className="sticky bottom-0 z-10 -mx-4 flex flex-col gap-2 border-t border-border bg-card/95 px-4 py-3 shadow-lg backdrop-blur md:-mx-8 md:px-8"
    >
      <FormError message={publishErrorMessage(editor.publishError)} />
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div className="flex min-w-0 flex-col gap-0.5" role="status">
          <p className="text-sm font-medium text-foreground">{describeBatch(summary)}</p>
          <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
            {editor.evaluating && <Loader2 className="size-3.5 animate-spin" aria-hidden />}
            {editor.gate.reason ?? (dirty ? 'Pronto para publicar: a escala passa a valer na hora.' : 'A escala publicada é a que vale. Edite e publique quando terminar.')}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="ghost" size="sm" disabled={!editor.canUndo || editor.publishing} onClick={editor.undo}>
            <Undo2 aria-hidden />
            Desfazer
          </Button>
          <ConfirmDialog
            trigger={
              <Button variant="outline" disabled={!dirty || editor.publishing}>
                Descartar alterações
              </Button>
            }
            title="Descartar as alterações pendentes?"
            description={`${describeBatch(summary)}. Nada disso foi publicado — a escala volta a ser a versão ${editor.base.summary.version}.`}
            confirmLabel="Descartar alterações"
            cancelLabel="Continuar editando"
            tone="destructive"
            onConfirm={editor.discard}
          />
          <Button disabled={!editor.gate.canPublish} pending={editor.publishing} onClick={editor.publish}>
            <Send aria-hidden />
            Publicar escala
          </Button>
        </div>
      </div>
    </div>
  )
}
