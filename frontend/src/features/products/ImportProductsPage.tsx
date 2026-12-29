import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, PlugZap, SearchX } from 'lucide-react'
import { useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, errorMessage } from '@/shared/api/errors'
import type { PosImportItem, PosImportResult } from '@/shared/api/schema'
import { formatNumber, plural } from '@/shared/lib/format'
import { foldText } from '@/shared/lib/utils'
import { BackLink } from '@/shared/ui/back-link'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { productsApi, productsKeys } from './api'
import { ImportRow } from './components/ImportRow'
import { linkable, startingChoices, toRequests, type Choice } from './lib/pos-import'
import { isPosNotReady, productErrorMessage, skippedReason } from './messages'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })
const LIST = 'flex flex-col divide-y divide-border rounded-lg border border-border bg-card'
/** Linhas à mostra de uma vez; a conta do Eyemobile pode ter centenas de produtos. */
const PAGE = 100

/** `/produtos/importar` — trazer os produtos do Eyemobile para o cadastro (Stage 10.5 do backend). */
export function ImportProductsPage() {
  const { can } = useSession()
  return (
    <Page className="max-w-4xl">
      <PageHeader
        title="Trazer produtos do Eyemobile"
        eyebrow={<BackLink to="/produtos">Produtos</BackLink>}
        description="Confira o que entra. Nenhum produto daqui muda de nome ou de grupo, e o que já tem código fica como está."
      />
      {can('manage_products') ? <Importer /> : <ErrorState error={FORBIDDEN} />}
    </Page>
  )
}

function Importer() {
  const [result, setResult] = useState<PosImportResult | null>(null)
  // Só relê quando a pessoa pede: a leitura vai ao Eyemobile, e a conferência não pode mudar sozinha.
  const preview = useQuery({
    queryKey: productsKeys.posImport,
    queryFn: productsApi.previewImport,
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
    refetchOnReconnect: false,
  })
  const reread = () => {
    setResult(null)
    void preview.refetch()
  }

  if (result) return <Result result={result} onReread={reread} />
  if (preview.isFetching) {
    return (
      <div className="flex flex-col gap-3" role="status">
        <p className="text-sm text-muted-foreground">Lendo os produtos no Eyemobile. Pode levar alguns segundos.</p>
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }
  if (preview.isError) return <Unread error={preview.error} onRetry={reread} />
  return (
    <Review
      key={preview.dataUpdatedAt}
      items={preview.data?.items ?? []}
      onDone={setResult}
      onReread={reread}
    />
  )
}

function Unread({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const { can } = useSession()
  if (!isPosNotReady(error)) return <ErrorState error={new Error(productErrorMessage(error), { cause: error })} onRetry={onRetry} />
  const owner = can('manage_pos_connection')
  return (
    <EmptyState
      icon={PlugZap}
      title="O Eyemobile não está ligado"
      action={
        <>
          {owner && (
            <Button asChild>
              <Link to="/configuracoes/eyemobile">Abrir Configurações › Eyemobile</Link>
            </Button>
          )}
          <Button variant="outline" onClick={onRetry}>
            Tentar de novo
          </Button>
        </>
      }
    >
      <p>{errorMessage(error)}.</p>
      <p>{owner ? 'Grave as chaves do Eyemobile e volte aqui.' : 'Quem grava as chaves do Eyemobile é o dono, em Configurações › Eyemobile.'}</p>
    </EmptyState>
  )
}

interface ReviewProps {
  items: PosImportItem[]
  onDone: (result: PosImportResult) => void
  onReread: () => void
}

function Review({ items, onDone, onReread }: ReviewProps) {
  const queryClient = useQueryClient()
  const fresh = useMemo(() => items.filter((item) => item.status === 'new'), [items])
  const linked = items.filter((item) => item.status === 'linked')
  const invalid = items.filter((item) => item.status === 'invalid')
  const [choices, setChoices] = useState(() => startingChoices(fresh))
  const [search, setSearch] = useState('')
  const [limit, setLimit] = useState(PAGE)

  // Os grupos que já existem e a quem ligar. Sem esta leitura, dá para cadastrar do mesmo jeito.
  const products = useQuery({ queryKey: productsKeys.list(true), queryFn: () => productsApi.listAll(true) })
  const candidates = useMemo(() => linkable(products.data ?? []), [products.data])
  const groups = useMemo(() => [...new Set((products.data ?? []).flatMap((product) => product.group ?? []))].sort(), [products.data])

  const picked = fresh.flatMap((item) => choices[item.pos_code] ?? []).filter((choice) => choice.picked)
  const links = picked.filter((choice) => choice.productId)
  const creates = picked.length - links.length
  const unnamed = picked.filter((choice) => !choice.productId && choice.name.trim() === '').length
  const taken = new Set(links.map((choice) => choice.productId))
  // Desmarcar uma linha solta o produto para outra; marcá-la de novo repete, e o servidor recusaria tudo.
  const repeated =
    links.length > taken.size ? links.find((choice, index) => links.findIndex((other) => other.productId === choice.productId) < index) : undefined
  const repeatedName = repeated && [...fresh.flatMap((item) => item.same_name), ...candidates].find(({ id }) => id === repeated.productId)?.name

  const visible = useMemo(() => {
    const needle = foldText(search.trim())
    return fresh.filter((item) => foldText(item.name).includes(needle) || foldText(item.pos_code).includes(needle))
  }, [fresh, search])

  const change = (code: string, patch: Partial<Choice>) =>
    setChoices((current) => {
      const before = current[code]
      return before ? { ...current, [code]: { ...before, ...patch } } : current
    })
  const pickVisible = (value: boolean) =>
    setChoices((current) => ({
      ...current,
      ...Object.fromEntries(visible.flatMap(({ pos_code: code }) => (current[code] ? [[code, { ...current[code], picked: value }]] : []))),
    }))

  const send = useMutation({
    mutationFn: async () => {
      const total: PosImportResult = { created: [], linked: [], skipped: [] }
      for (const request of toRequests(fresh, choices)) {
        const part = await productsApi.importProducts(request)
        total.created.push(...part.created)
        total.linked.push(...part.linked)
        total.skipped.push(...part.skipped)
      }
      return total
    },
    onSuccess: (total) => {
      const entered = total.created.length + total.linked.length
      if (entered > 0) toast.success(`${plural(entered, 'produto trazido', 'produtos trazidos')} do Eyemobile.`)
      onDone(total)
    },
    // Também na falha: com mais de um pedido, os primeiros podem ter entrado.
    onSettled: () => void queryClient.invalidateQueries({ queryKey: productsKeys.all }),
  })

  if (items.length === 0) {
    return (
      <EmptyState icon={SearchX} title="O Eyemobile não tem nenhum produto" action={<Reread onClick={onReread} />}>
        Cadastre os produtos no caixa e leia de novo.
      </EmptyState>
    )
  }

  return (
    <>
      <p className="text-sm" role="status">
        {plural(items.length, 'produto', 'produtos')} no Eyemobile: {plural(fresh.length, 'novo', 'novos')},{' '}
        {plural(linked.length, 'já cadastrado', 'já cadastrados')} e {plural(invalid.length, 'que não cabe', 'que não cabem')}.
      </p>

      {fresh.length === 0 ? (
        <EmptyState icon={CheckCircle2} title="Nada novo no Eyemobile" action={<Reread onClick={onReread} />}>
          Todo produto de lá que cabe no cadastro já está aqui.
        </EmptyState>
      ) : (
        <section aria-labelledby="import-new" className="flex flex-col gap-3">
          <h2 id="import-new" className="text-base font-semibold">
            Novos
          </h2>
          <div className="flex flex-col gap-3 md:flex-row md:items-end">
            <Field id="import-search" label="Buscar por nome ou código" className="md:w-72">
              {(aria) => (
                <Input
                  type="search"
                  autoComplete="off"
                  className="max-md:h-11 max-md:text-base"
                  value={search}
                  onChange={(event) => {
                    setSearch(event.target.value)
                    setLimit(PAGE)
                  }}
                  {...aria}
                />
              )}
            </Field>
            <div className="flex gap-2">
              <Button variant="outline" className="max-md:h-11" disabled={visible.length === 0} onClick={() => pickVisible(true)}>
                Marcar {search.trim() ? 'os encontrados' : 'todos'}
              </Button>
              <Button variant="outline" className="max-md:h-11" disabled={visible.length === 0} onClick={() => pickVisible(false)}>
                Desmarcar
              </Button>
            </div>
          </div>
          {visible.length === 0 ? (
            <p className="text-sm text-muted-foreground">Nenhum produto novo combina com a busca.</p>
          ) : (
            <ul aria-labelledby="import-new" className={LIST}>
              {visible.slice(0, limit).map((item) => {
                const choice = choices[item.pos_code]
                return choice && <ImportRow key={item.pos_code} item={item} choice={choice} candidates={candidates} taken={taken} onChange={change} />
              })}
            </ul>
          )}
          {visible.length > limit && (
            <Button variant="outline" className="w-full max-md:h-11 md:w-fit" onClick={() => setLimit(limit + PAGE)}>
              Mostrar mais ({formatNumber(visible.length - limit)} abaixo)
            </Button>
          )}
          <datalist id="import-groups">
            {groups.map((group) => (
              <option key={group} value={group} />
            ))}
          </datalist>
        </section>
      )}

      {invalid.length > 0 && (
        <section aria-labelledby="import-invalid" className="flex flex-col gap-2">
          <h2 id="import-invalid" className="text-base font-semibold">
            Não cabem no cadastro
          </h2>
          <p className="text-sm text-muted-foreground">Corrija no Eyemobile e leia de novo.</p>
          <ul aria-labelledby="import-invalid" className={LIST}>
            {invalid.map((item) => (
              <Line key={item.pos_code} name={item.name} code={item.pos_code}>
                {item.problem}
              </Line>
            ))}
          </ul>
        </section>
      )}
      {linked.length > 0 && (
        <details className="flex flex-col gap-2">
          <summary className="flex min-h-11 w-fit cursor-pointer items-center rounded-sm text-sm font-medium underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden">
            Ver {plural(linked.length, 'já cadastrado', 'já cadastrados')}
          </summary>
          <ul aria-label="Já cadastrados" className={LIST}>
            {linked.map((item) => (
              <Line key={item.pos_code} name={item.name} code={item.pos_code}>
                {item.product && `aqui é “${item.product.name}”${item.product.active ? '' : ', desativado'}. Nada muda.`}
              </Line>
            ))}
          </ul>
        </details>
      )}

      {fresh.length > 0 && (
        <div className="flex flex-col gap-3 border-t border-border pt-4">
          {links.length > 0 && (
            <Callout tone="info" title={`${plural(links.length, 'produto daqui recebe', 'produtos daqui recebem')} o código do Eyemobile`}>
              Confira em “Liga a”. A venda desse código passa a baixar a ficha técnica do produto ligado.
            </Callout>
          )}
          <FormError message={unnamed > 0 ? `${plural(unnamed, 'produto marcado está', 'produtos marcados estão')} sem nome.` : null} />
          <FormError
            message={repeated ? `“${repeatedName ?? 'O mesmo produto'}” está em mais de uma linha. Deixe uma só: um produto tem um código.` : null}
          />
          <FormError
            message={send.isError ? `${productErrorMessage(send.error)} Se não souber o que entrou, tente de novo: repetir não duplica nada.` : null}
          />
          <Button
            className="w-full max-md:h-11 sm:w-fit"
            pending={send.isPending}
            disabled={picked.length === 0 || unnamed > 0 || repeated !== undefined}
            onClick={() => send.mutate()}
          >
            {actionLabel(creates, links.length)}
          </Button>
        </div>
      )}
    </>
  )
}

function actionLabel(creates: number, links: number): string {
  if (creates + links === 0) return 'Marque o que trazer'
  if (links === 0) return `Cadastrar ${plural(creates, 'produto', 'produtos')}`
  if (creates === 0) return `Ligar ${plural(links, 'produto', 'produtos')}`
  return `Cadastrar ${formatNumber(creates)} e ligar ${formatNumber(links)}`
}

const Reread = ({ onClick }: { onClick: () => void }) => (
  <Button variant="outline" onClick={onClick}>
    Ler o Eyemobile de novo
  </Button>
)

function Line({ name, code, children }: { name: string; code: string; children: ReactNode }) {
  return (
    <li className="flex flex-col gap-0.5 px-3 py-2.5 text-sm">
      <span className="font-medium wrap-anywhere">
        {name} <span className="tabular font-normal text-muted-foreground">Cód. {code}</span>
      </span>
      <span className="text-muted-foreground wrap-anywhere first-letter:uppercase">{children}</span>
    </li>
  )
}

function Result({ result: { created, linked, skipped }, onReread }: { result: PosImportResult; onReread: () => void }) {
  const entered = created.length + linked.length
  return (
    <section aria-label="Resultado" className="flex flex-col gap-4">
      <Callout
        tone={entered > 0 ? 'positive' : 'warning'}
        title={
          entered === 0
            ? 'Nenhum produto entrou'
            : [created.length > 0 && plural(created.length, 'produto cadastrado', 'produtos cadastrados'), linked.length > 0 && plural(linked.length, 'ligado', 'ligados')]
                .filter(Boolean)
                .join(' e ')
        }
      >
        {created.length > 0 && 'Falta a ficha técnica dos que foram cadastrados, para a venda baixar o estoque.'}
      </Callout>
      {linked.length > 0 && (
        <div className="flex flex-col gap-2">
          <h2 id="import-linked" className="text-base font-semibold">
            Ligados
          </h2>
          <ul aria-labelledby="import-linked" className={LIST}>
            {linked.map((product) => (
              <Line key={product.id} name={product.name} code={product.pos_code ?? ''}>
                recebeu o código. O resto não mudou.
              </Line>
            ))}
          </ul>
        </div>
      )}
      {skipped.length > 0 && (
        <div className="flex flex-col gap-2">
          <h2 id="import-skipped" className="text-base font-semibold">
            Ficaram de fora
          </h2>
          <ul aria-labelledby="import-skipped" className={LIST}>
            {skipped.map((item) => (
              <li key={item.pos_code} className="px-3 py-2.5 text-sm wrap-anywhere">
                <span className="tabular font-medium">Cód. {item.pos_code}</span>: {skippedReason(item)}
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        <Button asChild>
          <Link to="/produtos">Ver produtos</Link>
        </Button>
        <Reread onClick={onReread} />
      </div>
    </section>
  )
}
