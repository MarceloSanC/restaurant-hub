import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Package, Plus, Trash2 } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { ApiError, errorCode } from '@/shared/api/errors'
import type { Recipe, StockItem } from '@/shared/api/schema'
import { BackLink } from '@/shared/ui/back-link'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardFooter } from '@/shared/ui/card'
import { Field, FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { Select } from '@/shared/ui/select'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { parseQuantity, QuantityInput, useRefreshStock, useStock } from '@/entities/inventory'
import { useSession } from '@/entities/session'
import { useCurrentUnit, useWorkspace } from '@/entities/workspace'
import { productsApi, productsKeys } from './api'
import { describeRecipe, mergeLines, sameAs, toItems, toLines, type RecipeLine } from './lib/recipe'
import { isRecipeConflict, productErrorMessage } from './messages'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/** O filtro da lista de produtos viaja no estado do link, para o "voltar" cair onde a pessoa estava. */
export interface FromProducts {
  search?: string
}

/** `/produtos/:productId/ficha` — o que cada porção vendida tira do estoque (Stage 9.5 do backend). */
export function RecipePage() {
  const { productId = '' } = useParams()
  const { can } = useSession()
  const allowed = can('manage_products')
  const from = useLocation().state as FromProducts | null
  const back = `/produtos${from?.search ?? ''}`

  const products = useQuery({ queryKey: productsKeys.list(true), queryFn: () => productsApi.listAll(true), enabled: allowed })
  const recipe = useQuery({
    queryKey: productsKeys.recipe(productId),
    queryFn: () => productsApi.recipe(productId),
    enabled: allowed,
    // O formulário nasce da leitura: uma cópia guardada de outra visita começaria a edição já velha.
    gcTime: 0,
    refetchOnWindowFocus: false,
  })
  const product = products.data?.find((p) => p.id === productId)

  return (
    <Page className="max-w-2xl gap-4">
      <PageHeader
        title="Ficha técnica"
        eyebrow={<BackLink to={back}>Produtos</BackLink>}
        description={
          <>
            {product && <strong className="block text-base wrap-anywhere text-foreground">{product.name}</strong>}
            O que sai do estoque a cada porção vendida. Vale para todas as unidades.
          </>
        }
      />
      {!allowed ? (
        <ErrorState error={FORBIDDEN} />
      ) : recipe.isPending || products.isPending ? (
        <div className="flex flex-col gap-2" aria-busy="true" aria-label="Carregando a ficha técnica">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : recipe.isError ? (
        <ErrorState
          error={errorCode(recipe.error) === 'product_not_found' ? new Error(productErrorMessage(recipe.error)) : recipe.error}
          onRetry={() => void recipe.refetch()}
        />
      ) : (
        <RecipeForm key={productId} recipe={recipe.data} productName={product?.name ?? 'este produto'} back={back} />
      )}
    </Page>
  )
}

const inputId = (ingredientId: string) => `recipe-${ingredientId}`

function RecipeForm({ recipe, productName, back }: { recipe: Recipe; productName: string; back: string }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const refreshStock = useRefreshStock()
  // O cadastro de insumos se lê por unidade; o nome e a medida são os mesmos em todas.
  const workspace = useWorkspace()
  const { unitId } = useCurrentUnit()
  const stock = useStock(unitId ?? '', unitId !== null)

  /** A ficha sobre a qual se grava; troca quando outra pessoa salva no meio da edição. */
  const [base, setBase] = useState(recipe)
  const [lines, setLines] = useState(() => toLines(recipe))
  const [conflict, setConflict] = useState(false)
  const [submitted, setSubmitted] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  const dirty = !sameAs(lines, base)
  // Gravou: enquanto a lista de produtos carrega esta tela ainda está montada, e fechar não perde nada.
  const unsaved = dirty && !saved
  useEffect(() => {
    if (!unsaved) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [unsaved])

  const available = stock.data?.filter((item) => !lines.some((line) => line.ingredient_id === item.ingredient_id))
  const isGone = (line: RecipeLine) => stock.isSuccess && !stock.data.some((item) => item.ingredient_id === line.ingredient_id)

  function done() {
    setSaved(true)
    toast.success(lines.length > 0 ? `Ficha de ${productName} salva.` : `Ficha de ${productName} esvaziada.`)
    void queryClient.invalidateQueries({ queryKey: productsKeys.all })
    void navigate(back)
  }

  async function takeInTheOtherEdit() {
    const fresh = await productsApi.recipe(base.product_id)
    // A gravação anterior entrou e a resposta se perdeu: a "outra pessoa" é esta mesma.
    if (sameAs(lines, fresh)) return done()
    setLines(mergeLines(base, lines, fresh))
    setBase(fresh)
    setConflict(true)
    setSubmitted(false)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (saving) return
    setSubmitted(true)
    setProblem(null)
    const items = toItems(lines)
    if (!items) {
      const wrong = lines.find((line) => !parseQuantity(line.text, line.measure).ok)
      if (wrong) document.getElementById(inputId(wrong.ingredient_id))?.focus()
      return
    }
    if (items.length === 0 && base.items.length === 0) {
      setProblem('Adicione ao menos um insumo à ficha.')
      return
    }
    if (!dirty) {
      void navigate(back)
      return
    }
    setSaving(true)
    try {
      await productsApi.saveRecipe(base.product_id, { items, expected_version: base.version })
      done()
    } catch (error) {
      if (isRecipeConflict(error)) {
        try {
          await takeInTheOtherEdit()
        } catch (reload) {
          setProblem(`Outra pessoa mudou esta ficha, e não deu para ler como ela ficou. ${productErrorMessage(reload)}`)
        }
      } else {
        if (errorCode(error) === 'ingredient_not_found') refreshStock()
        setProblem(productErrorMessage(error))
      }
    } finally {
      setSaving(false)
    }
  }

  function add(item: StockItem) {
    const { ingredient_id, name, measure } = item
    setLines((current) => [...current, { ingredient_id, name, measure, text: '' }])
    setProblem(null)
  }

  return (
    <Card>
      <CardContent className="flex flex-col gap-4 p-4 sm:p-5">
        {conflict && (
          <Callout tone="warning" title="Outra pessoa mudou esta ficha enquanto você editava">
            <p className="wrap-anywhere">Ela gravou: {describeRecipe(base)}.</p>
            <p>
              O que você mudou continua abaixo; o que você não mexeu ficou como ela deixou. Confira e salve, ou volte para Produtos para
              deixar a ficha dela.
            </p>
          </Callout>
        )}
        {/* O "adicionar" fica fora do formulário de salvar: Enter na escolha do insumo não grava a ficha. */}
        <form id="recipe-form" onSubmit={(event) => void submit(event)} noValidate>
          {lines.length === 0 ? (
            <EmptyState icon={Package} title="Nenhum insumo na ficha">
              {base.items.length > 0
                ? 'Se salvar assim, o produto volta para a lista dos sem ficha, e a venda dele não dá baixa em nada.'
                : 'Escolha abaixo o primeiro insumo e diga quanto vai em uma porção.'}
            </EmptyState>
          ) : (
            <ul aria-label="Insumos da ficha" className="flex flex-col divide-y divide-border">
              {lines.map((line) => {
                const { ingredient_id: id, name, measure, text } = line
                const parsed = parseQuantity(text, measure)
                const gone = isGone(line)
                return (
                  <li key={id} className="flex items-start gap-2 py-3 first:pt-0">
                    <Field
                      id={inputId(id)}
                      label={<span className="wrap-anywhere">{name}</span>}
                      className="min-w-0 flex-1"
                      error={gone ? 'Este insumo foi apagado do cadastro. Tire-o da ficha.' : submitted && !parsed.ok ? parsed.problem : undefined}
                    >
                      {(aria) => (
                        <QuantityInput
                          measure={measure}
                          autoFocus={text === ''}
                          value={text}
                          onChange={(event) =>
                            setLines((current) => current.map((l) => (l.ingredient_id === id ? { ...l, text: event.target.value } : l)))
                          }
                          {...aria}
                        />
                      )}
                    </Field>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="mt-5 max-md:size-11"
                      aria-label={`Tirar ${name} da ficha`}
                      title="Tirar da ficha"
                      onClick={() => setLines((current) => current.filter((l) => l.ingredient_id !== id))}
                    >
                      <Trash2 aria-hidden />
                    </Button>
                  </li>
                )
              })}
            </ul>
          )}
        </form>

        {stock.isError ? (
          <ErrorState error={stock.error} onRetry={() => void stock.refetch()} />
        ) : available ? (
          <AddIngredient items={available} registered={stock.data?.length ?? 0} unitId={unitId ?? ''} onAdd={add} />
        ) : workspace.isSuccess && unitId === null ? (
          <Callout tone="info" title="Não dá para adicionar insumos com esta conta">
            A lista de insumos é lida por uma unidade, e esta conta não está em nenhuma. Peça ao dono para incluir você em uma.
          </Callout>
        ) : (
          <Skeleton className="h-16 w-full" />
        )}
        <FormError message={problem} />
      </CardContent>
      <CardFooter className="flex-col-reverse items-stretch sm:flex-row sm:justify-end">
        <Button asChild variant="outline">
          <Link to={back}>Cancelar</Link>
        </Button>
        <Button type="submit" form="recipe-form" pending={saving}>
          Salvar ficha
        </Button>
      </CardFooter>
    </Card>
  )
}

function AddIngredient({
  items,
  registered,
  unitId,
  onAdd,
}: {
  items: StockItem[]
  registered: number
  unitId: string
  onAdd: (item: StockItem) => void
}) {
  const [chosen, setChosen] = useState('')
  const item = items.find((i) => i.ingredient_id === chosen)

  if (items.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        {registered === 0 ? 'Nenhum insumo cadastrado ainda.' : 'Todos os insumos cadastrados já estão na ficha.'}{' '}
        <Link to={`/u/${unitId}/estoque`} className="font-medium text-accent underline-offset-4 hover:underline">
          Cadastrar insumo no Estoque
        </Link>
      </p>
    )
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!item) return
    onAdd(item)
    setChosen('')
  }

  return (
    <form onSubmit={submit} className="flex items-end gap-2 border-t border-border pt-4">
      <Field id="recipe-add" label="Adicionar insumo" className="min-w-0 flex-1">
        {(aria) => (
          <Select className="max-md:h-11 max-md:text-base" value={item ? chosen : ''} onChange={(event) => setChosen(event.target.value)} {...aria}>
            <option value="">Escolha…</option>
            {items.map((i) => (
              <option key={i.ingredient_id} value={i.ingredient_id}>
                {i.name}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <Button type="submit" variant="outline" className="max-md:h-11" disabled={!item}>
        <Plus aria-hidden />
        Adicionar
      </Button>
    </form>
  )
}
