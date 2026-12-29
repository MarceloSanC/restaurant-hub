import { useQuery } from '@tanstack/react-query'
import { NotebookPen, Pencil } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError } from '@/shared/api/errors'
import type { MenuItem } from '@/shared/api/schema'
import { formatCurrency, formatNumber } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { menuApi, menuKeys } from './api'
import { MenuItemDialog } from './components/MenuItemDialog'
import { splitMenu } from './model'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/** `/cardapio` — preço, descrição, ordem e o que aparece, para todas as unidades (Stage 11.2). */
export function EditMenuPage() {
  const { can } = useSession()
  const allowed = can('manage_products')
  // Sempre relido ao entrar: o produto recém-cadastrado tem de estar na lista.
  const items = useQuery({ queryKey: menuKeys.items(), queryFn: menuApi.items, enabled: allowed, staleTime: 0 })
  const [editing, setEditing] = useState<MenuItem | null>(null)
  const { offered, hidden } = splitMenu(items.data ?? [])

  return (
    <Page>
      <PageHeader
        title="Editar o cardápio"
        description="Preço, descrição e ordem valem em todas as unidades. O que esgotou é marcado no Cardápio de cada unidade."
        actions={
          allowed && (
            <Button asChild variant="outline">
              <Link to="/produtos">Cadastro de produtos</Link>
            </Button>
          )
        }
      />
      {!allowed ? (
        <ErrorState error={FORBIDDEN} />
      ) : items.isError && !items.data ? (
        <ErrorState error={items.error} onRetry={() => void items.refetch()} />
      ) : !items.data ? (
        <PageSkeleton rows={6} />
      ) : items.data.length === 0 ? (
        <EmptyState
          icon={NotebookPen}
          title="Nenhum produto cadastrado"
          action={
            <Button asChild>
              <Link to="/produtos">Cadastrar produtos</Link>
            </Button>
          }
        >
          O cardápio é montado com os produtos do restaurante. Cadastre o primeiro para dar preço a ele.
        </EmptyState>
      ) : (
        <>
          <section aria-labelledby="menu-offered" className="flex flex-col gap-4">
            <h2 id="menu-offered" className="text-base font-semibold text-foreground">
              No cardápio
            </h2>
            {offered.length === 0 && <p className="text-sm text-muted-foreground">Nada ainda. Escolha um produto abaixo e dê um preço a ele.</p>}
            {offered.map((group) => (
              <div key={group.name ?? ''} className="flex flex-col gap-2">
                <h3 className="text-sm font-semibold text-foreground">{group.name ?? 'Outros'}</h3>
                <Items label={group.name ?? 'Outros'} items={group.items} onEdit={setEditing} />
              </div>
            ))}
          </section>
          {hidden.length > 0 && (
            <section aria-labelledby="menu-hidden" className="flex flex-col gap-2">
              <h2 id="menu-hidden" className="text-base font-semibold text-foreground">
                Fora do cardápio <span className="tabular font-normal text-muted-foreground">{formatNumber(hidden.length)}</span>
              </h2>
              <Items label="Fora do cardápio" items={hidden} onEdit={setEditing} />
            </section>
          )}
        </>
      )}
      <MenuItemDialog item={editing} onClose={() => setEditing(null)} />
    </Page>
  )
}

function Items({ label, items, onEdit }: { label: string; items: MenuItem[]; onEdit: (item: MenuItem) => void }) {
  return (
    <ul aria-label={label} className="grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3">
      {items.map((item) => (
        <li key={item.product_id} className="flex min-w-0 items-start gap-3 rounded-lg border border-border bg-card px-3 py-2 shadow-xs">
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <h4 className="text-sm font-medium wrap-anywhere text-foreground">{item.name}</h4>
            {item.description && <p className="line-clamp-2 text-sm wrap-anywhere text-muted-foreground">{item.description}</p>}
            <p className="tabular flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              {item.price === null ? <Badge variant="warning">Sem preço</Badge> : formatCurrency(item.price)}
              <span>Ordem {item.position}</span>
            </p>
          </div>
          <Button variant="ghost" size="sm" className="h-9" aria-label={`Editar no cardápio: ${item.name}`} onClick={() => onEdit(item)}>
            <Pencil aria-hidden />
            Editar
          </Button>
        </li>
      ))}
    </ul>
  )
}
