import { useQuery } from '@tanstack/react-query'
import { Pencil, Plus, SearchX, Tag } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ApiError } from '@/shared/api/errors'
import type { Product } from '@/shared/api/schema'
import { formatNumber, plural } from '@/shared/lib/format'
import { cn, foldText, groupBy } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Switch } from '@/shared/ui/controls'
import { Field, Label } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { productsApi, productsKeys } from './api'
import { ProductDialog, type ProductTarget } from './components/ProductDialog'
import { ProductStatusDialog } from './components/ProductStatusDialog'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })
const PARAM = { search: 'q', inactive: 'desativados' } as const
const collator = new Intl.Collator('pt-BR', { numeric: true })

/** `/produtos` — o que o restaurante vende, por grupo (Stage 9.1 do backend). */
export function ProductsPage() {
  const { can } = useSession()
  const allowed = can('manage_products')
  const [params, setParams] = useSearchParams()
  const [target, setTarget] = useState<ProductTarget | null>(null)

  const search = params.get(PARAM.search) ?? ''
  const showInactive = params.get(PARAM.inactive) === '1'
  const products = useQuery({
    queryKey: productsKeys.list(showInactive),
    queryFn: () => productsApi.listAll(showInactive),
    enabled: allowed,
  })

  const all = products.data
  const groups = useMemo(
    () => [...new Set((all ?? []).flatMap((product) => product.group ?? []))].sort(collator.compare),
    [all],
  )
  const visible = useMemo(() => {
    const needle = foldText(search.trim())
    return (all ?? [])
      .filter((p) => [p.name, p.group, p.pos_code].some((text) => text !== null && foldText(text).includes(needle)))
      .sort((a, b) => collator.compare(a.name, b.name))
  }, [all, search])

  function setParam(key: string, value: string | null) {
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        if (value) next.set(key, value)
        else next.delete(key)
        return next
      },
      // Sem `flushSync` o roteador atualiza em transição, e quem digita depressa perde letras na busca.
      { replace: true, flushSync: true },
    )
  }

  if (!allowed) {
    return (
      <Page>
        <PageHeader title="Produtos" />
        <ErrorState error={FORBIDDEN} />
      </Page>
    )
  }

  const total = all?.length ?? 0
  const newButton = (
    <Button onClick={() => setTarget({ product: null })}>
      <Plus aria-hidden />
      Novo produto
    </Button>
  )

  return (
    <Page>
      <PageHeader
        title="Produtos"
        description="O que o restaurante vende, em todas as unidades. O código é o mesmo do caixa."
        actions={products.isSuccess && newButton}
      />

      {products.isError && !all ? (
        <ErrorState error={products.error} onRetry={() => void products.refetch()} />
      ) : (
        <>
          <div className="flex flex-col gap-3 md:flex-row md:items-end">
            <Field id="product-search" label="Buscar por nome, grupo ou código" className="md:w-72">
              {(aria) => (
                <Input
                  type="search"
                  autoComplete="off"
                  placeholder="Ex.: pizza"
                  value={search}
                  onChange={(event) => setParam(PARAM.search, event.target.value)}
                  {...aria}
                />
              )}
            </Field>
            <div className="flex min-h-9 items-center gap-2">
              <Switch
                id="product-show-inactive"
                checked={showInactive}
                onCheckedChange={(checked) => setParam(PARAM.inactive, checked ? '1' : null)}
              />
              <Label htmlFor="product-show-inactive">Mostrar desativados</Label>
            </div>
            {total > 0 && (
              <p className="text-sm text-muted-foreground md:ml-auto md:flex md:min-h-9 md:items-center" aria-live="polite">
                {visible.length === total
                  ? plural(total, 'produto', 'produtos')
                  : `${formatNumber(visible.length)} de ${plural(total, 'produto', 'produtos')}`}
              </p>
            )}
          </div>

          {products.isPending ? (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3" aria-busy="true" aria-label="Carregando os produtos">
              {Array.from({ length: 6 }, (_, index) => (
                <Skeleton key={index} className="h-20 w-full" />
              ))}
            </div>
          ) : total === 0 ? (
            <EmptyState icon={Tag} title={showInactive ? 'Nenhum produto ainda' : 'Nenhum produto à venda'} action={newButton}>
              {showInactive
                ? 'Cadastre o que o restaurante vende, com o código que o caixa usa.'
                : 'Cadastre o que o restaurante vende, com o código que o caixa usa. O que foi desativado aparece em “Mostrar desativados”.'}
            </EmptyState>
          ) : visible.length === 0 ? (
            <EmptyState
              icon={SearchX}
              title="Nenhum produto encontrado"
              action={
                <Button variant="outline" size="sm" onClick={() => setParam(PARAM.search, null)}>
                  Limpar busca
                </Button>
              }
            >
              Nenhum produto combina com a busca.
            </EmptyState>
          ) : (
            <ProductGroups products={visible} onEdit={(product) => setTarget({ product })} />
          )}
        </>
      )}

      <ProductDialog target={target} groups={groups} onClose={() => setTarget(null)} />
    </Page>
  )
}

/** Um bloco por grupo, em ordem de nome; os sem grupo no fim. */
function ProductGroups({ products, onEdit }: { products: Product[]; onEdit: (product: Product) => void }) {
  // "Sem grupo" é ausência, nunca texto vazio (o backend o recusa): a chave vazia não colide.
  const groups = [...groupBy(products, (product) => product.group ?? '')].sort(([a], [b]) =>
    a === '' ? 1 : b === '' ? -1 : collator.compare(a, b),
  )
  return groups.map(([group, items], index) => (
    <section key={group} aria-labelledby={`product-group-${index}`} className="flex flex-col gap-2">
      <h2 id={`product-group-${index}`} className="flex min-w-0 items-baseline gap-2 text-sm font-semibold">
        <span className="truncate" title={group || undefined}>
          {group || 'Sem grupo'}
        </span>
        <span className="tabular font-normal text-muted-foreground">{formatNumber(items.length)}</span>
      </h2>
      <ul aria-labelledby={`product-group-${index}`} className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
        {items.map((product) => (
          <ProductCard key={product.id} product={product} onEdit={() => onEdit(product)} />
        ))}
      </ul>
    </section>
  ))
}

function ProductCard({ product, onEdit }: { product: Product; onEdit: () => void }) {
  return (
    <li className={cn('flex min-w-0 flex-col gap-1 rounded-lg border border-border p-3 shadow-xs', product.active ? 'bg-card' : 'bg-muted')}>
      <div className="flex items-baseline gap-2">
        <h3 className={cn('min-w-0 flex-1 truncate text-sm font-medium', !product.active && 'text-muted-foreground')} title={product.name}>
          {product.name}
        </h3>
        {!product.active && <Badge variant="outline">Desativado</Badge>}
        <span className="tabular max-w-28 shrink-0 truncate text-sm text-muted-foreground" title={product.pos_code ?? undefined}>
          {product.pos_code ? `Cód. ${product.pos_code}` : 'Sem código'}
        </span>
      </div>
      <div className="-mx-1.5 -mb-1.5 flex justify-end gap-1">
        <Button variant="ghost" size="sm" className="h-9" aria-label={`Editar ${product.name}`} onClick={onEdit}>
          <Pencil aria-hidden />
          Editar
        </Button>
        <ProductStatusDialog product={product} />
      </div>
    </li>
  )
}
