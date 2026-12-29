import type { Ref } from 'react'
import { formatCurrency } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { FormError } from '@/shared/ui/field'
import { changeLine, DraftLines, totalOf, type CheckedLine } from '@/entities/table-orders'
import type { useTablePage } from '../hooks'
import { isUnconfirmed, sendErrorMessage } from '../messages'
import type { TableVisit } from '../visit'

interface Props {
  ref: Ref<HTMLElement>
  visit: TableVisit
  /** As linhas conferidas com o cardápio que está na tela. */
  lines: CheckedLine[]
  locked: boolean
  send: ReturnType<typeof useTablePage>['send']
  onEdit: (next: Partial<TableVisit>) => void
}

/** O pedido em montagem e o envio. O preço e o esgotado que mudaram aparecem aqui antes de o pedido sair. */
export function Cart({ ref, visit, lines, locked, send, onEdit }: Props) {
  const unconfirmed = visit.requestId !== null && !send.isPending
  const blocked = !unconfirmed && lines.some((line) => line.problem)
  const outcome = send.data
  return (
    <section
      ref={ref}
      aria-label="Seu pedido"
      tabIndex={-1}
      className="flex scroll-mt-4 flex-col gap-4 rounded-lg border border-border bg-card p-4 shadow-xs focus-visible:outline-hidden"
    >
      <h2 className="text-base font-semibold text-foreground">Seu pedido</h2>
      {/* Sempre na página: o leitor de tela só anuncia o que muda dentro de uma região que já existia. */}
      <div role="status" className="empty:hidden">
        {outcome?.kind === 'placed' && lines.length === 0 && (
          <Callout tone="positive" title="Pedido enviado à cozinha">
            {outcome.repriced && <>O preço mudou na hora do envio. </>}
            Ficou em {formatCurrency(outcome.total)}. Acompanhe em “Pedidos da mesa”.
          </Callout>
        )}
      </div>
      {lines.length === 0 ? (
        <p className="text-sm text-muted-foreground">Toque nos produtos do cardápio para montar o pedido.</p>
      ) : (
        <>
          <DraftLines lines={lines} locked={locked} onChange={(key, next) => onEdit({ lines: changeLine(visit.lines, key, next) })} />
          <div className="flex items-baseline justify-between gap-3 border-t border-border pt-3">
            <span className="text-sm text-muted-foreground">Total deste pedido</span>
            <span className="tabular text-lg font-semibold text-foreground">{formatCurrency(totalOf(lines))}</span>
          </div>
          {outcome?.kind === 'menu_changed' && (
            <FormError message="O cardápio mudou agora há pouco, e nada foi enviado. Confira o que está marcado acima e envie de novo." />
          )}
          <FormError message={send.error && !isUnconfirmed(send.error) ? sendErrorMessage(send.error) : null} />
          {unconfirmed && (
            <div role="alert">
              <Callout tone="warning" title="Não deu para confirmar se o pedido chegou">
                Pode enviar de novo: o mesmo pedido não entra duas vezes. Se ele já aparece em “Pedidos da mesa”, chegou.
              </Callout>
            </div>
          )}
          <Button size="lg" className="h-11" pending={send.isPending} disabled={blocked} onClick={() => send.mutate({ visit, shown: lines })}>
            {unconfirmed ? 'Enviar de novo' : 'Enviar pedido'}
          </Button>
          {unconfirmed && (
            <Button variant="ghost" onClick={() => onEdit({ requestId: null, lines: [] })}>
              Largar este pedido e montar outro
            </Button>
          )}
          {blocked && <p className="text-sm text-negative">Tire do pedido o que não está mais disponível para enviar.</p>}
        </>
      )}
    </section>
  )
}
