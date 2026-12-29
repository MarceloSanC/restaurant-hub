import { CalendarOff, CalendarX2, CheckCircle2, PackageMinus, Upload } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { errorCode } from '@/shared/api/errors'
import type { SalesDay, SoldProduct } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import { formatDayLong, formatDecimal, formatInstant, formatCurrency, plural } from '@/shared/lib/format'
import { fromCents, toCents } from '@/shared/lib/money'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Switch } from '@/shared/ui/controls'
import { Dialog, DialogHeader, SheetContent } from '@/shared/ui/dialog'
import { Label } from '@/shared/ui/field'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { depletionPath } from '@/entities/inventory'
import { useModules } from '@/entities/modules'
import { useSession } from '@/entities/session'
import { useAuthorLabel } from '@/entities/users'
import { useLinkedCodes, useSalesDay } from '../hooks'

/** O dia aberto: o que foi vendido, de onde veio e o que não tem produto cadastrado. */
export function DaySheet({ unitId, day, onClose }: { unitId: string; day: IsoDate | null; onClose: () => void }) {
  return (
    <Dialog open={day !== null} onOpenChange={(open) => !open && onClose()}>
      {day && (
        <SheetContent>
          <DayDetail unitId={unitId} day={day} />
        </SheetContent>
      )}
    </Dialog>
  )
}

function DayDetail({ unitId, day }: { unitId: string; day: IsoDate }) {
  const sales = useSalesDay(unitId, day)
  const authorLabel = useAuthorLabel()
  const notImported = errorCode(sales.error) === 'sales_day_not_found'
  const { can, tenantId } = useSession()
  const hasStock = useModules(tenantId).preferences.inventory && can('manage_stock')

  return (
    <>
      <DialogHeader title={formatDayLong(day)} description={sales.data ? originOf(sales.data, authorLabel) : undefined} />
      {/* O dia que passou a "sem venda" também se refaz lá: a baixa anterior volta ao estoque. */}
      {hasStock && sales.data && !notImported && (
        <Button asChild variant="outline" size="sm" className="h-9 self-start">
          <Link to={depletionPath(unitId, day)}>
            <PackageMinus aria-hidden />
            Ver baixa no estoque
          </Link>
        </Button>
      )}
      {sales.isPending ? (
        <div className="flex flex-col gap-2" aria-busy="true" aria-label="Carregando a venda do dia">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : notImported ? (
        <EmptyState
          icon={CalendarX2}
          title="Dia não importado"
          action={
            <Button asChild variant="outline" size="sm">
              <Link to={`/u/${unitId}/vendas/importar`}>
                <Upload aria-hidden />
                Importar arquivo
              </Link>
            </Button>
          }
        >
          A venda deste dia ainda não chegou, então ela não entra no total do mês.
        </EmptyState>
      ) : sales.isError && !sales.data ? (
        <ErrorState error={sales.error} onRetry={() => void sales.refetch()} />
      ) : sales.data && sales.data.products.length === 0 ? (
        <EmptyState icon={CalendarOff} title="Sem venda neste dia">
          O dia foi importado e não teve nenhuma venda.
        </EmptyState>
      ) : (
        sales.data && <SoldProducts sales={sales.data} />
      )}
    </>
  )
}

function originOf({ source, imported_by, imported_by_name, imported_at }: SalesDay, authorLabel: ReturnType<typeof useAuthorLabel>): string {
  const origin = source === 'file' ? 'Arquivo enviado' : 'Sincronizado com o Eyemobile'
  const at = `em ${formatInstant(imported_at)}`
  return imported_by === null ? `${origin} automaticamente ${at}.` : `${origin} ${at}. Quem: ${authorLabel(imported_by, imported_by_name)}.`
}

function SoldProducts({ sales }: { sales: SalesDay }) {
  const codes = useLinkedCodes()
  const [onlyUnlinked, setOnlyUnlinked] = useState(false)
  const isUnlinked = (product: SoldProduct) => codes.isSuccess && !codes.data.has(product.product_code)

  const products = [...sales.products].sort((a, b) => toCents(b.amount) - toCents(a.amount))
  const unlinked = products.filter(isUnlinked)
  const visible = onlyUnlinked ? unlinked : products
  const unlinkedAmount = fromCents(unlinked.reduce((sum, product) => sum + toCents(product.amount), 0))

  return (
    <>
      <p className="tabular text-2xl font-semibold tracking-tight">
        {formatCurrency(sales.amount)}{' '}
        <span className="text-sm font-normal tracking-normal text-muted-foreground">
          em {plural(products.length, 'produto', 'produtos')}
        </span>
      </p>

      {codes.isError ? (
        <Callout
          tone="warning"
          title="Não deu para conferir os produtos ligados"
          action={
            <Button variant="outline" size="sm" onClick={() => void codes.refetch()}>
              Conferir de novo
            </Button>
          }
        />
      ) : unlinked.length > 0 ? (
        <>
          <Callout tone="warning" title={`${plural(unlinked.length, 'vendido', 'vendidos')} sem produto ligado: ${formatCurrency(unlinkedAmount)}`}>
            Cadastre cada um em{' '}
            <Link to="/produtos" className="font-medium text-foreground underline underline-offset-4">
              Produtos
            </Link>{' '}
            com o mesmo código do caixa que aparece aqui.
          </Callout>
          <div className="flex min-h-9 items-center gap-2">
            <Switch id="only-unlinked" checked={onlyUnlinked} onCheckedChange={setOnlyUnlinked} />
            <Label htmlFor="only-unlinked">Só sem produto ligado ({unlinked.length})</Label>
          </div>
        </>
      ) : (
        codes.isSuccess && (
          <p className="flex items-center gap-1.5 text-sm text-positive">
            <CheckCircle2 className="size-4 shrink-0" aria-hidden />
            Tudo o que foi vendido tem produto ligado.
          </p>
        )
      )}

      <ul aria-label="Produtos vendidos" className="flex flex-col divide-y divide-border">
        {visible.map((product) => (
          <li key={product.product_code} className="flex items-start gap-3 py-2.5 text-sm">
            <div className="flex min-w-0 flex-1 flex-col gap-1">
              <span className="font-medium wrap-anywhere">{product.product_name}</span>
              <span className="tabular text-xs wrap-anywhere text-muted-foreground">
                Cód. {product.product_code} · quantidade {formatDecimal(product.quantity)}
              </span>
              {isUnlinked(product) && (
                <Badge variant="warning" className="w-fit">
                  Sem produto ligado
                </Badge>
              )}
            </div>
            <span className="tabular shrink-0 font-semibold">{formatCurrency(product.amount)}</span>
          </li>
        ))}
      </ul>
    </>
  )
}
