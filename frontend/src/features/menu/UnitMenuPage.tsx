import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { NotebookPen, Pencil, SearchX } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError } from '@/shared/api/errors'
import type { MenuProduct } from '@/shared/api/schema'
import { formatCurrency } from '@/shared/lib/format'
import { foldText } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Switch } from '@/shared/ui/controls'
import { Field, Label } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { menuApi, menuKeys } from './api'
import { menuErrorMessage } from './model'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/** `/u/:unitId/cardapio` — o que a unidade vende agora, para a equipe marcar o que esgotou (Stage 11.2). */
export function UnitMenuPage() {
  const { unitId = '' } = useParams()
  const { can } = useSession()
  const allowed = can('operate_menu')
  const manages = can('manage_products')
  const [search, setSearch] = useState('')
  const menu = useQuery({
    queryKey: menuKeys.unit(unitId),
    queryFn: () => menuApi.unitMenu(unitId),
    enabled: allowed,
    // Outra pessoa da equipe pode marcar o esgotado: a tela fica aberta no balcão.
    staleTime: 0,
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
  })

  const needle = foldText(search.trim())
  const groups = (menu.data?.groups ?? [])
    .map((group) => ({ ...group, products: group.products.filter((p) => foldText(`${p.name} ${group.name ?? ''}`).includes(needle)) }))
    .filter((group) => group.products.length > 0)

  return (
    <Page>
      <PageHeader
        title="Cardápio"
        description="O que esta unidade vende agora. Marcar como esgotado vale só aqui e aparece na hora para o cliente."
        actions={
          manages && (
            <Button asChild variant="outline">
              <Link to="/cardapio">
                <Pencil aria-hidden />
                Editar o cardápio
              </Link>
            </Button>
          )
        }
      />
      {!allowed ? (
        <ErrorState error={FORBIDDEN} />
      ) : menu.isError && !menu.data ? (
        <ErrorState error={menu.error} onRetry={() => void menu.refetch()} />
      ) : !menu.data ? (
        <PageSkeleton rows={6} />
      ) : menu.data.groups.length === 0 ? (
        <EmptyState
          icon={NotebookPen}
          title="O cardápio está vazio"
          action={
            manages && (
              <Button asChild>
                <Link to="/cardapio">Montar o cardápio</Link>
              </Button>
            )
          }
        >
          Aparece aqui o produto ativo que está no cardápio e tem preço.{!manages && ' Quem monta o cardápio é o dono ou o gerente.'}
        </EmptyState>
      ) : (
        <>
          <Field id="unit-menu-search" label="Buscar no cardápio" className="md:w-72">
            {(aria) => (
              <Input
                type="search"
                autoComplete="off"
                placeholder="Ex.: calabresa"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                className="max-md:text-base"
                {...aria}
              />
            )}
          </Field>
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
            <section key={group.name ?? ''} className="flex flex-col gap-2">
              <h2 className="text-sm font-semibold text-foreground">{group.name ?? 'Outros'}</h2>
              <ul aria-label={group.name ?? 'Outros'} className="grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3">
                {group.products.map((product) => (
                  <SoldOutRow key={product.product_id} unitId={unitId} product={product} />
                ))}
              </ul>
            </section>
          ))}
        </>
      )}
    </Page>
  )
}

function SoldOutRow({ unitId, product }: { unitId: string; product: MenuProduct }) {
  const queryClient = useQueryClient()
  const { product_id: id, name, price, sold_out: soldOut } = product
  const mark = useMutation({
    mutationFn: (next: boolean) => menuApi.setSoldOut(unitId, id, next),
    onSuccess: async (_, next) => {
      toast.success(next ? `${name}: esgotado nesta unidade.` : `${name}: de volta à venda.`)
      await queryClient.invalidateQueries({ queryKey: menuKeys.unit(unitId) })
    },
    onError: (error) => toast.error(`${name} ficou como estava. ${menuErrorMessage(error)}`),
  })
  return (
    <li className="flex min-h-14 items-center gap-3 rounded-lg border border-border bg-card px-3 py-2 shadow-xs">
      <div className="flex min-w-0 flex-1 flex-col">
        <h3 className="text-sm font-medium wrap-anywhere text-foreground">{name}</h3>
        <span className="tabular text-sm text-muted-foreground">{formatCurrency(price)}</span>
      </div>
      <Label htmlFor={`sold-out-${id}`} className="flex min-h-11 cursor-pointer items-center">
        Esgotado
      </Label>
      <Switch
        id={`sold-out-${id}`}
        aria-label={`Esgotado: ${name}`}
        checked={mark.isPending ? mark.variables : soldOut}
        disabled={mark.isPending}
        onCheckedChange={(next) => mark.mutate(next)}
      />
    </li>
  )
}
