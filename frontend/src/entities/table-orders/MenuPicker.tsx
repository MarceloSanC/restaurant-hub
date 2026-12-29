import { Plus, SearchX } from 'lucide-react'
import { useMemo, useState } from 'react'
import type { MenuProduct, UnitMenu } from '@/shared/api/schema'
import { formatCurrency } from '@/shared/lib/format'
import { cn, foldText } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Field } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { EmptyState } from '@/shared/ui/states'
import { ORDER_LINES_MAX, type DraftLine } from './draft'

interface Props {
  menu: UnitMenu
  draft: readonly DraftLine[]
  /** Ausente, o cardápio é só para ler. */
  onAdd?: (product: MenuProduct) => void
  /** A descrição de cada produto: serve a quem escolhe; quem anota já conhece o prato. */
  descriptions?: boolean
}

const CARD = 'flex h-full min-h-14 w-full items-center gap-3 rounded-lg border border-border bg-card px-3 py-2 text-left shadow-xs'

/** O cardápio por grupo, com busca; tocar num produto o põe no pedido. */
export function MenuPicker({ menu, draft, onAdd, descriptions = false }: Props) {
  const [search, setSearch] = useState('')
  const full = draft.length >= ORDER_LINES_MAX
  const groups = useMemo(() => {
    const needle = foldText(search.trim())
    return menu.groups
      .map((group) => ({ ...group, products: group.products.filter((p) => foldText(`${p.name} ${group.name ?? ''}`).includes(needle)) }))
      .filter((group) => group.products.length > 0)
  }, [menu, search])
  const inDraft = (id: string) => draft.reduce((sum, l) => (l.product.product_id === id ? sum + l.quantity : sum), 0)

  return (
    <section aria-label="Cardápio" className="flex min-w-0 flex-col gap-5">
      <Field id="menu-search" label="Buscar no cardápio">
        {(aria) => (
          <Input
            type="search"
            autoComplete="off"
            placeholder="Ex.: calabresa"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="max-md:text-base"
            {...aria}
          />
        )}
      </Field>
      {full && onAdd && <Callout tone="warning">Um pedido leva até {ORDER_LINES_MAX} itens. Envie este e faça outro com o restante.</Callout>}
      {groups.length === 0 && (
        <EmptyState
          icon={SearchX}
          title="Nenhum produto encontrado"
          action={
            <Button variant="outline" onClick={() => setSearch('')}>
              Limpar busca
            </Button>
          }
        />
      )}
      {groups.map((group) => (
        <div key={group.name ?? ''} className="flex flex-col gap-2">
          <h2 className="text-sm font-semibold text-foreground">{group.name ?? 'Outros'}</h2>
          <ul
            aria-label={group.name ?? 'Outros'}
            className={cn('grid grid-cols-1 gap-2', descriptions ? 'sm:max-md:grid-cols-2 lg:grid-cols-2' : 'sm:grid-cols-2')}
          >
            {group.products.map((product) => {
              const count = inDraft(product.product_id)
              const content = (
                <>
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span className="text-sm font-medium wrap-anywhere text-foreground">{product.name}</span>
                    {descriptions && product.description && (
                      <span className="text-sm wrap-anywhere text-muted-foreground">{product.description}</span>
                    )}
                    <span className="tabular text-sm text-muted-foreground">{formatCurrency(product.price)}</span>
                  </span>
                  {product.sold_out ? (
                    <Badge variant="negative">Esgotado</Badge>
                  ) : count > 0 ? (
                    <Badge variant="accent">{count} no pedido</Badge>
                  ) : (
                    onAdd && <Plus className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                  )}
                </>
              )
              return (
                <li key={product.product_id}>
                  {onAdd ? (
                    <button
                      type="button"
                      disabled={product.sold_out || full}
                      onClick={() => onAdd(product)}
                      className={cn(
                        CARD,
                        'transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden disabled:pointer-events-none disabled:opacity-60',
                      )}
                    >
                      {content}
                    </button>
                  ) : (
                    <div className={cn(CARD, product.sold_out && 'opacity-60')}>{content}</div>
                  )}
                </li>
              )
            })}
          </ul>
        </div>
      ))}
    </section>
  )
}
