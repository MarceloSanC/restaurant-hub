import { FileUp, ReceiptText, Undo2 } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { ApiError } from '@/shared/api/errors'
import type { ListedInvoice } from '@/shared/api/schema'
import { formatCurrency, formatDecimal, formatInstant, plural } from '@/shared/lib/format'
import { BackLink } from '@/shared/ui/back-link'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useRefreshStock } from '@/entities/inventory'
import { useAuthorLabel } from '@/entities/users'
import { useSession } from '@/entities/session'
import { useCurrentUnit } from '@/entities/workspace'
import { stockApi } from './api'
import { useInvoices } from './hooks'
import { formatTaxId } from './lib/invoice-file'
import { invoiceErrorMessage } from './lib/messages'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/** `/u/:unitId/estoque/notas` — as notas que já entraram no estoque da unidade, e o estorno delas (Stage 9.4 do backend). */
export function InvoicesPage() {
  const { unitId = '' } = useParams()
  const { can } = useSession()
  const { unit } = useCurrentUnit()
  const allowed = can('manage_stock')
  const invoices = useInvoices(unitId, allowed)
  const authorLabel = useAuthorLabel()
  const items = invoices.data?.pages.flat() ?? []

  return (
    <Page className="max-w-3xl gap-4">
      <PageHeader
        title="Notas de compra"
        eyebrow={<BackLink to={`/u/${unitId}/estoque`}>Estoque</BackLink>}
        description={`O que entrou no estoque ${unit ? `da unidade ${unit.name}` : 'desta unidade'} pelo XML do fornecedor.`}
        actions={
          allowed && (
            <Button asChild>
              <Link to={`/u/${unitId}/estoque/notas/nova`}>
                <FileUp aria-hidden />
                Lançar nota
              </Link>
            </Button>
          )
        }
      />
      {!allowed ? (
        <ErrorState error={FORBIDDEN} />
      ) : invoices.isPending ? (
        <div className="flex flex-col gap-2" aria-busy="true" aria-label="Carregando as notas">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : invoices.isError && items.length === 0 ? (
        <ErrorState error={invoices.error} onRetry={() => void invoices.refetch()} />
      ) : items.length === 0 ? (
        <EmptyState icon={ReceiptText} title="Nenhuma nota lançada nesta unidade">
          Tenha em mãos o arquivo .xml que o fornecedor manda com a nota e toque em “Lançar nota”.
        </EmptyState>
      ) : (
        <>
          <p className="text-xs text-muted-foreground">
            O sistema não fica sabendo se o fornecedor cancelar uma nota depois. Se isso acontecer, estorne-a aqui.
          </p>
          <ul aria-label="Notas de compra" className="flex flex-col gap-3">
            {items.map((invoice) => (
              <InvoiceCard key={invoice.invoice_id} unitId={unitId} invoice={invoice} authorLabel={authorLabel} />
            ))}
          </ul>
          {invoices.isFetchNextPageError && <ErrorState error={invoices.error} onRetry={() => void invoices.fetchNextPage()} />}
          {invoices.hasNextPage && !invoices.isFetchNextPageError && (
            <Button variant="outline" pending={invoices.isFetchingNextPage} onClick={() => void invoices.fetchNextPage()}>
              Ver notas mais antigas
            </Button>
          )}
        </>
      )}
    </Page>
  )
}

function InvoiceCard({
  unitId,
  invoice,
  authorLabel,
}: {
  unitId: string
  invoice: ListedInvoice
  authorLabel: ReturnType<typeof useAuthorLabel>
}) {
  const { received_by, received_by_name, reversed_by, reversed_by_name, reversed_at, not_stock_items: leftOut } = invoice
  return (
    <li className="flex flex-col gap-2 rounded-lg border border-border bg-card p-3 text-sm shadow-xs sm:flex-row sm:items-end">
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <div className="flex items-baseline gap-2">
          <h2 className="min-w-0 font-medium wrap-anywhere">{invoice.supplier_name}</h2>
          {reversed_at && <Badge>Estornada</Badge>}
        </div>
        <p className="tabular text-xs text-muted-foreground">
          Nota nº {invoice.number}, série {invoice.series} · {formatTaxId(invoice.supplier_tax_id)}
        </p>
        <p className="text-xs wrap-anywhere text-muted-foreground">
          Lançada em <time dateTime={invoice.received_at}>{formatInstant(invoice.received_at)}</time> · {authorLabel(received_by, received_by_name)}
        </p>
        {reversed_at && reversed_by && (
          <p className="text-xs wrap-anywhere text-muted-foreground">
            Estornada em <time dateTime={reversed_at}>{formatInstant(reversed_at)}</time> · {authorLabel(reversed_by, reversed_by_name)}
          </p>
        )}
        {leftOut.length > 0 && (
          <details className="mt-1 text-xs">
            <summary className="cursor-pointer py-1">{plural(leftOut.length, 'item não é estoque', 'itens não são estoque')}</summary>
            <ul className="flex flex-col gap-1 pl-4 text-muted-foreground">
              {leftOut.map((item) => (
                <li key={item.item_number} className="wrap-anywhere">
                  {item.description}{' '}
                  <span className="tabular">
                    ({formatDecimal(item.sold_quantity, 4)} {item.item_unit} · {formatCurrency(item.total)})
                  </span>
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
      {!reversed_at && <ReverseInvoiceDialog unitId={unitId} invoice={invoice} />}
    </li>
  )
}

function ReverseInvoiceDialog({ unitId, invoice }: { unitId: string; invoice: ListedInvoice }) {
  const refresh = useRefreshStock()

  async function confirm() {
    try {
      await stockApi.reverseInvoice(unitId, invoice.invoice_id)
    } catch (error) {
      throw new Error(invoiceErrorMessage(error), { cause: error })
    }
    refresh()
    toast.success(`Nota nº ${invoice.number} estornada.`)
  }

  return (
    <ConfirmDialog
      trigger={
        <Button variant="outline" size="sm" className="h-9 shrink-0" aria-label={`Estornar nota nº ${invoice.number} de ${invoice.supplier_name}`}>
          <Undo2 aria-hidden />
          Estornar
        </Button>
      }
      title={`Estornar a nota nº ${invoice.number}?`}
      description="Tudo o que ela pôs no estoque sai do saldo, e o histórico guarda os dois lançamentos. Depois disso, a mesma nota pode ser lançada de novo."
      confirmLabel="Estornar nota"
      tone="destructive"
      onConfirm={confirm}
      onDismiss={refresh}
    />
  )
}
