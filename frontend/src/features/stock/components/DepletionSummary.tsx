import { useMutation, useQueryClient } from '@tanstack/react-query'
import { PackageMinus, RefreshCw } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { ConsultedSalesDepletion, IngredientDepletion, SalesDepletion } from '@/shared/api/schema'
import { formatDate, formatInstant, plural } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent } from '@/shared/ui/card'
import { FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { formatQuantity, stockKeys, useRefreshStock } from '@/entities/inventory'
import { useAuthorLabel } from '@/entities/users'
import { stockApi } from '../api'
import { balanceAfter, isClosedByCount, isDayOpen, isPending, isSalePartial, statusOf, type DepletionStatus } from '../lib/depletion'
import { depletionErrorMessage } from '../lib/messages'

const STATUS: Record<DepletionStatus, { label: string; tone: 'warning' | 'positive' | 'neutral'; text: string }> = {
  to_deplete: { label: 'Ainda não baixado', tone: 'warning', text: 'Confira abaixo o que sai de cada insumo e dê baixa.' },
  to_redo: {
    label: 'Falta refazer',
    tone: 'warning',
    text: 'A venda, um produto ou uma ficha técnica mudou depois da baixa. Refazer troca a baixa anterior pela nova: substitui, não soma.',
  },
  done: {
    label: 'Baixado',
    tone: 'positive',
    text: 'Se a venda ou uma ficha técnica mudar, volte aqui para refazer: a baixa nova substitui esta, não soma.',
  },
  nothing: { label: 'Nada a baixar', tone: 'neutral', text: 'Nada do que foi vendido sai do estoque por enquanto. Veja abaixo o que ficou de fora.' },
}

function announce(day: SalesDepletion, redone: boolean) {
  const date = formatDate(day.day)
  const done = redone ? `Baixa de ${date} refeita: a nova substituiu a anterior.` : `Baixa de ${date} feita.`
  if (day.ingredients.some((line) => line.negative && Number(line.depleted) > 0)) {
    toast.warning(`${done} Há saldo negativo: falta lançar alguma entrada.`)
  } else toast.success(done)
}

/** Como está o dia, quem o baixou e a ação que falta. */
export function DepletionSummary({ unitId, depletion, timezone }: { unitId: string; depletion: ConsultedSalesDepletion; timezone: string | null }) {
  const queryClient = useQueryClient()
  const refresh = useRefreshStock()
  const authorLabel = useAuthorLabel()
  const status = statusOf(depletion)
  const { label, tone, text } = STATUS[status]
  const redo = status === 'to_redo'
  const actionable = redo || status === 'to_deplete'
  const save = useMutation({
    mutationFn: () => stockApi.deplete(unitId, depletion.day),
    onSuccess: (saved) => {
      queryClient.setQueryData(stockKeys.depletion(unitId, depletion.day), saved)
      announce(saved, redo)
    },
    // Também na falha: se a baixa entrou sem a resposta chegar, a tela a mostra.
    onSettled: refresh,
  })

  return (
    <Card>
      <CardContent className="flex flex-col gap-3 p-4 sm:p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex min-w-0 flex-col items-start gap-1.5">
            <Badge variant={tone}>{label}</Badge>
            <p className="text-sm">{text}</p>
            {depletion.depleted_at && depletion.depleted_by && (
              <p className="text-xs wrap-anywhere text-muted-foreground">
                Última baixa em <time dateTime={depletion.depleted_at}>{formatInstant(depletion.depleted_at)}</time> ·{' '}
                {authorLabel(depletion.depleted_by, depletion.depleted_by_name)}
              </p>
            )}
          </div>
          {actionable && (
            <Button className="shrink-0 max-md:h-11" pending={save.isPending} onClick={() => save.mutate()}>
              {redo ? <RefreshCw aria-hidden /> : <PackageMinus aria-hidden />}
              {redo ? 'Refazer baixa' : 'Dar baixa'}
            </Button>
          )}
        </div>
        {timezone && status !== 'nothing' && <OpenDayNotice depletion={depletion} timezone={timezone} depleted={!actionable} />}
        <FormError message={save.isError ? depletionErrorMessage(save.error) : null} />
      </CardContent>
    </Card>
  )
}

/** A baixa de um dia aberto vale só para a venda que já chegou: diz isso antes e depois de baixar. */
function OpenDayNotice({ depletion, timezone, depleted }: { depletion: SalesDepletion; timezone: string; depleted: boolean }) {
  if (isDayOpen(depletion.day, timezone)) {
    return (
      <Callout tone="warning" title={depleted ? 'Baixa parcial: este dia ainda não acabou' : 'Este dia ainda não acabou'}>
        Ele vai até as 05:00 da manhã seguinte. {depleted ? 'Refaça' : 'Se baixar agora, refaça'} depois de importar o resto da venda. O insumo
        que for contado entre a baixa e a venda completa fica com o saldo da contagem: o que ele gastar depois não sai do estoque sozinho.
      </Callout>
    )
  }
  if (!isSalePartial(depletion, timezone)) return null
  return (
    <Callout tone="info" title="A venda foi importada antes de o dia acabar">
      Ela chegou em {formatInstant(depletion.sales_imported_at)}. Se a casa ainda vendeu depois disso, importe a venda de novo e refaça a baixa.
    </Callout>
  )
}

/** Insumo a insumo, o que sai (ou saiu) e como fica o saldo. O encerrado por contagem está nas pendências. */
export function DepletionLines({ unitId, depletion }: { unitId: string; depletion: SalesDepletion }) {
  const lines = depletion.ingredients.filter((line) => !isClosedByCount(line))
  if (lines.length === 0) return null
  const status = statusOf(depletion)
  return (
    <section aria-labelledby="depletion-lines" className="flex flex-col gap-2">
      <h2 id="depletion-lines" className="text-sm font-semibold">
        {status === 'done' ? 'O que saiu do estoque' : 'O que sai do estoque'}{' '}
        <span className="font-normal text-muted-foreground">{plural(lines.length, 'insumo', 'insumos')}</span>
      </h2>
      <ul
        aria-labelledby="depletion-lines"
        className="flex flex-col divide-y divide-border rounded-lg border border-border bg-card shadow-xs"
      >
        {lines.map((line) => (
          <LineRow key={line.ingredient_id} unitId={unitId} line={line} />
        ))}
      </ul>
      <p className="text-xs text-muted-foreground">
        A conta é o vendido vezes a ficha técnica de agora. Saldo negativo é aviso: falta lançar alguma entrada.
      </p>
    </section>
  )
}

function LineRow({ unitId, line }: { unitId: string; line: IngredientDepletion }) {
  const { ingredient_id, name, measure, consumed, depleted, balance } = line
  const pending = isPending(line)
  const redone = pending && Number(depleted) > 0
  const after = pending ? balanceAfter(line) : Number(balance)
  return (
    <li className="flex flex-col gap-1 px-3 py-2.5 text-sm sm:px-4">
      <div className="flex items-baseline gap-3">
        <Link
          to={`/u/${unitId}/estoque?insumo=${encodeURIComponent(ingredient_id)}`}
          className="min-w-0 flex-1 rounded-sm font-medium wrap-anywhere underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
        >
          {name}
        </Link>
        {after < 0 && <Badge variant="negative">Negativo</Badge>}
        <span className="tabular shrink-0 font-semibold">{formatQuantity(0 - Number(consumed), measure)}</span>
      </div>
      <p className="tabular text-xs text-muted-foreground">
        {redone && (Number(consumed) === 0 ? `Volta ao estoque: ${formatQuantity(depleted, measure)} · ` : `Era ${formatQuantity(`-${depleted}`, measure)} · `)}
        {pending ? `Saldo ${formatQuantity(balance, measure)} → ` : 'Saldo agora '}
        <span className={cn('font-medium', after < 0 ? 'text-negative' : 'text-foreground')}>{formatQuantity(after, measure)}</span>
      </p>
    </li>
  )
}
