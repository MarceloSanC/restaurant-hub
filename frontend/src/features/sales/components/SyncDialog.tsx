import { useMutation } from '@tanstack/react-query'
import { RefreshCw } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import type { SalesDayTotal, SyncSalesResponse } from '@/shared/api/schema'
import { addDays, dateRange, daysBetween, parseIsoDate, type IsoDate } from '@/shared/lib/datetime'
import { formatDate, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTrigger } from '@/shared/ui/dialog'
import { Field } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { Skeleton } from '@/shared/ui/skeleton'
import { useSession } from '@/entities/session'
import { salesApi } from '../api'
import { useRefreshSales, useStoredTotals } from '../hooks'
import { isConnectionProblem, isPosRefusal, salesErrorMessage } from '../lib/messages'
import { DayChanges, type DayChange } from './DayChanges'

/** Espelho de `MAX_SYNC_DAYS` do backend. */
const MAX_DAYS = 7

function isDay(value: string): boolean {
  try {
    return Boolean(parseIsoDate(value))
  } catch {
    return false
  }
}

/** As recusas de período do backend, ditas antes de enviar. */
function periodProblem(first: string, last: string, now: IsoDate): { first?: string; last?: string } {
  if (!isDay(first)) return { first: 'Escolha o primeiro dia.' }
  if (!isDay(last)) return { last: 'Escolha o último dia.' }
  if (last > now) return { last: 'Este dia ainda não chegou.' }
  if (last < first) return { last: 'O último dia é antes do primeiro.' }
  if (daysBetween(first, last) >= MAX_DAYS) return { last: `Escolha até ${MAX_DAYS} dias de cada vez.` }
  return {}
}

interface Synced {
  answer: SyncSalesResponse
  changes: DayChange[]
}

/** Buscar a venda no Eyemobile (Stage 10.3 do backend): o dia que já tem venda é substituído. */
export function SyncDialog({ unitId, now }: { unitId: string; now: IsoDate }) {
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="outline">
          <RefreshCw aria-hidden />
          Sincronizar
        </Button>
      </DialogTrigger>
      <DialogContent>
        <Sync unitId={unitId} now={now} />
      </DialogContent>
    </Dialog>
  )
}

function Sync({ unitId, now }: { unitId: string; now: IsoDate }) {
  const [synced, setSynced] = useState<Synced | null>(null)
  if (synced) return <Result synced={synced} now={now} />
  return <SyncForm unitId={unitId} now={now} onSynced={setSynced} />
}

function SyncForm({ unitId, now, onSynced }: { unitId: string; now: IsoDate; onSynced: (synced: Synced) => void }) {
  const { can } = useSession()
  const refresh = useRefreshSales()
  const [first, setFirst] = useState<string>(addDays(now, -1))
  const [last, setLast] = useState<string>(addDays(now, -1))
  const problem = periodProblem(first, last, now)
  const valid = !problem.first && !problem.last
  const days = valid ? dateRange(first, last) : []
  const stored = useStoredTotals(unitId, days)

  const sync = useMutation({
    mutationFn: async (totals: ReadonlyMap<IsoDate, SalesDayTotal>): Promise<Synced> => {
      const answer = await salesApi.sync(unitId, { first_day: first, last_day: last })
      const changes = answer.days.map(
        ({ day, amount, replaced, product_count }): DayChange => ({ day, amount, empty: product_count === 0, replaces: replaced, previous: totals.get(day) }),
      )
      return { answer, changes }
    },
    onSuccess: onSynced,
    // Também na falha: se a venda entrou sem a resposta chegar, a lista a mostra.
    onSettled: refresh,
  })
  const replaced = days.filter((day) => stored.totals.has(day)).length

  function submit(event: FormEvent) {
    event.preventDefault()
    if (valid && stored.status !== 'pending' && !sync.isPending) sync.mutate(stored.totals)
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <DialogHeader title="Sincronizar com o Eyemobile" description={`Busca a venda de até ${MAX_DAYS} dias de uma vez.`} />
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="sync-first" label="Primeiro dia" error={problem.first} required>
          {(aria) => (
            <Input type="date" className="max-md:h-11 max-md:text-base" max={now} value={first} disabled={sync.isPending} onChange={(e) => setFirst(e.target.value)} {...aria} />
          )}
        </Field>
        <Field id="sync-last" label="Último dia" error={problem.last} required>
          {(aria) => (
            <Input type="date" className="max-md:h-11 max-md:text-base" max={now} value={last} disabled={sync.isPending} onChange={(e) => setLast(e.target.value)} {...aria} />
          )}
        </Field>
      </div>

      {valid && last === now && (
        <Callout tone="warning" title="Hoje ainda não acabou">
          A venda de hoje entra só até agora. Sincronize este dia de novo amanhã.
        </Callout>
      )}
      {!valid ? null : stored.status === 'pending' && !sync.isPending ? (
        <Skeleton className="h-16 w-full" aria-busy="true" aria-label="Conferindo o que já está gravado" />
      ) : (
        <>
          {stored.status === 'error' ? (
            <Callout tone="warning" title="Não deu para conferir o que já está gravado">
              O dia que já tiver venda será substituído.
            </Callout>
          ) : (
            replaced > 0 && (
              <Callout tone="warning" title={`${plural(replaced, 'dia já tem', 'dias já têm')} venda gravada`}>
                Sincronizar troca a venda inteira de cada um pela do Eyemobile.
              </Callout>
            )
          )}
          <DayChanges
            label="Dias a sincronizar"
            changes={days.map((day) => ({ day, amount: null, replaces: stored.totals.has(day), previous: stored.totals.get(day) }))}
          />
        </>
      )}

      {sync.isError && (
        <Callout
          tone="negative"
          title={isPosRefusal(sync.error) ? 'Nenhum dia foi gravado' : 'Não deu para sincronizar'}
          action={
            isConnectionProblem(sync.error) &&
            can('manage_pos_connection') && (
              <Button asChild variant="outline" size="sm">
                <Link to="/configuracoes/eyemobile">Configurar</Link>
              </Button>
            )
          }
        >
          {salesErrorMessage(sync.error)}
        </Callout>
      )}
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={sync.isPending} disabled={!valid || stored.status === 'pending'}>
          {replaced > 0 ? `Sincronizar e substituir ${plural(replaced, 'dia', 'dias')}` : `Sincronizar${valid ? ` ${plural(days.length, 'dia', 'dias')}` : ''}`}
        </Button>
      </DialogFooter>
    </form>
  )
}

function Result({ synced: { answer, changes }, now }: { synced: Synced; now: IsoDate }) {
  const { kept_days: kept, refund_count: refunds, unmatched_sale_count: unmatched } = answer
  return (
    <div className="flex flex-col gap-4">
      <DialogHeader
        title={changes.length > 0 ? `Venda de ${plural(changes.length, 'dia gravada', 'dias gravada')}` : 'Nenhum dia mudou'}
        description="Resposta do Eyemobile."
      />
      {changes.length > 0 && <DayChanges label="O que foi gravado" changes={changes} done />}
      {kept.length > 0 && (
        <Callout tone="info" title="Ficou a venda enviada por arquivo">
          O Eyemobile não tem venda em {kept.map(formatDate).join(', ')}, e o que já estava gravado não foi apagado. Se houve venda no caixa, confira a loja ligada a esta unidade.
        </Callout>
      )}
      {changes.some((change) => change.day === now) && (
        <Callout tone="warning" title="A venda de hoje está incompleta">
          Sincronize este dia de novo amanhã.
        </Callout>
      )}
      {refunds > 0 && (
        <Callout tone="warning" title={plural(refunds, 'devolução não descontada', 'devoluções não descontadas')}>
          O total mostra o que foi vendido, sem tirar o que foi devolvido.
        </Callout>
      )}
      {unmatched > 0 && (
        <Callout tone="warning" title={plural(unmatched, 'venda com valor diferente', 'vendas com valor diferente')}>
          Nelas, a soma dos produtos não bate com o total cobrado, por exemplo por gorjeta ou desconto. O total do dia usa a soma dos produtos.
        </Callout>
      )}
      <DialogFooter>
        <DialogClose asChild>
          <Button>Concluir</Button>
        </DialogClose>
      </DialogFooter>
    </div>
  )
}
