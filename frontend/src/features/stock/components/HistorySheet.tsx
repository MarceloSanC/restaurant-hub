import { Undo2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { StockEntry, StockItem } from '@/shared/api/schema'
import { formatInstant } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { Dialog, DialogHeader, SheetContent } from '@/shared/ui/dialog'
import { toast } from '@/shared/ui/misc'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { formatQuantity, useRefreshStock } from '@/entities/inventory'
import { useSession } from '@/entities/session'
import { useAuthorName } from '@/entities/users'
import { stockApi } from '../api'
import { useStockEntries } from '../hooks'
import { reversalState } from '../lib/ledger'
import { movementErrorMessage } from '../lib/messages'
import { DeleteIngredientDialog, RenameIngredientDialog } from './IngredientDialogs'

/** O insumo aberto: saldo, o histórico de quem lançou o quê e quando, estorno e o cadastro. */
export function HistorySheet({ unitId, item, onClose }: { unitId: string; item: StockItem | null; onClose: () => void }) {
  return (
    <Dialog open={item !== null} onOpenChange={(open) => !open && onClose()}>
      {item && (
        <SheetContent>
          <History unitId={unitId} item={item} onClose={onClose} />
        </SheetContent>
      )}
    </Dialog>
  )
}

function History({ unitId, item, onClose }: { unitId: string; item: StockItem; onClose: () => void }) {
  const { can } = useSession()
  const history = useStockEntries(unitId, item.ingredient_id)
  const authorName = useAuthorName()
  const entries = history.data?.pages.flat() ?? []
  const canRename = can('manage_tenant')
  // Com lançamento aqui, o servidor recusaria; com lançamento só em outra unidade, a recusa explica.
  const canDelete = history.isSuccess && entries.length === 0

  return (
    <>
      <DialogHeader
        title={
          <span className="line-clamp-2 wrap-anywhere" title={item.name}>
            {item.name}
          </span>
        }
        description={
          <>
            Saldo:{' '}
            <span className={cn('tabular font-semibold', item.negative ? 'text-negative' : 'text-foreground')}>
              {formatQuantity(item.balance, item.measure)}
            </span>
          </>
        }
      />
      {(canRename || canDelete) && (
        <div className="flex flex-wrap gap-2">
          {canRename && <RenameIngredientDialog item={item} />}
          {canDelete && <DeleteIngredientDialog unitId={unitId} item={item} onDeleted={onClose} />}
        </div>
      )}

      {history.isPending ? (
        <div className="flex flex-col gap-2" aria-busy="true" aria-label="Carregando o histórico">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : history.isError && entries.length === 0 ? (
        <ErrorState error={history.error} onRetry={() => void history.refetch()} />
      ) : entries.length === 0 ? (
        <EmptyState title="Nenhum lançamento nesta unidade">Lance uma entrada ou uma contagem para o saldo começar.</EmptyState>
      ) : (
        <>
          <p className="text-xs text-muted-foreground">
            Lançou errado? Estorne a entrada ou a perda; nota de compra sai inteira, em Notas de compra. Depois de uma contagem não é preciso: ela já acertou o saldo.
          </p>
          <ol aria-label="Histórico" className="flex flex-col divide-y divide-border">
            {entries.map((entry) => (
              <EntryRow key={entry.number} unitId={unitId} item={item} entry={entry} entries={entries} author={authorName(entry.recorded_by)} />
            ))}
          </ol>
          {history.isFetchNextPageError && <ErrorState error={history.error} onRetry={() => void history.fetchNextPage()} />}
          {history.hasNextPage && !history.isFetchNextPageError && (
            <Button variant="outline" pending={history.isFetchingNextPage} onClick={() => void history.fetchNextPage()}>
              Ver lançamentos mais antigos
            </Button>
          )}
        </>
      )}
    </>
  )
}

function titleOf(entry: StockEntry): string {
  switch (entry.kind) {
    case 'receipt':
      return 'Entrada'
    case 'loss':
      return 'Perda'
    case 'count':
      return 'Contagem'
    case 'reversal':
      return `Estorno do nº ${entry.reverses}`
    case 'invoice':
      return 'Nota de compra'
    default:
      // A venda do dia traz tipo próprio (Stage 9.6 do backend).
      return 'Lançamento'
  }
}

function EntryRow({
  unitId,
  item,
  entry,
  entries,
  author,
}: {
  unitId: string
  item: StockItem
  entry: StockEntry
  entries: readonly StockEntry[]
  author: string
}) {
  const state = reversalState(entry, entries)
  return (
    <li className="flex flex-col gap-1 py-3 text-sm">
      <div className="flex items-baseline gap-2">
        <span className="tabular shrink-0 text-xs text-muted-foreground">nº {entry.number}</span>
        <span className="font-medium">{titleOf(entry)}</span>
        {state === 'reversed' && <Badge>Estornado</Badge>}
        <span className={cn('tabular ml-auto shrink-0 font-semibold', state === 'reversed' && 'text-muted-foreground line-through')}>
          {entry.kind === 'count' ? formatQuantity(entry.balance_after, item.measure) : formatQuantity(entry.delta, item.measure, true)}
        </span>
      </div>
      <div className="flex items-end gap-2">
        <div className="flex min-w-0 flex-1 flex-col gap-0.5 text-xs text-muted-foreground">
          <span className={cn('tabular', entry.negative && 'text-negative')}>
            {entry.kind === 'count'
              ? Number(entry.delta) === 0
                ? 'Conferiu com o saldo'
                : `Diferença de ${formatQuantity(entry.delta, item.measure, true)}`
              : `Saldo depois: ${formatQuantity(entry.balance_after, item.measure)}`}
          </span>
          <span className="truncate" title={author}>
            {author}
          </span>
          <time dateTime={entry.recorded_at}>{formatInstant(entry.recorded_at)}</time>
          {entry.note && <span className="wrap-anywhere text-foreground">{entry.note}</span>}
        </div>
        {state === 'reversible' && <ReverseDialog unitId={unitId} item={item} entry={entry} />}
        {state === 'invoice' && (
          <Button asChild variant="ghost" size="sm" className="h-9 shrink-0">
            <Link to={`/u/${unitId}/estoque/notas`}>Ver notas</Link>
          </Button>
        )}
      </div>
    </li>
  )
}

function ReverseDialog({ unitId, item, entry }: { unitId: string; item: StockItem; entry: StockEntry }) {
  const refresh = useRefreshStock()
  const what = entry.kind === 'receipt' ? 'entrada' : 'perda'
  const quantity = formatQuantity(entry.delta.replace('-', ''), item.measure)

  async function confirm() {
    try {
      await stockApi.reverse(unitId, item.ingredient_id, { entry_number: entry.number })
    } catch (error) {
      throw new Error(movementErrorMessage(error), { cause: error })
    }
    refresh()
    toast.success(`${entry.kind === 'receipt' ? 'Entrada' : 'Perda'} de ${quantity} estornada.`)
  }

  return (
    <ConfirmDialog
      trigger={
        <Button variant="ghost" size="sm" className="h-9 shrink-0" aria-label={`Estornar ${what} nº ${entry.number}`}>
          <Undo2 aria-hidden />
          Estornar
        </Button>
      }
      title={`Estornar a ${what} de ${quantity}?`}
      description={`${entry.kind === 'receipt' ? 'A quantidade sai do' : 'A quantidade volta para o'} saldo de ${item.name}. O lançamento continua no histórico, marcado como estornado.`}
      confirmLabel={`Estornar ${what}`}
      onConfirm={confirm}
      onDismiss={refresh}
    />
  )
}
