import { Loader2, Map, Phone } from 'lucide-react'
import type { CourierOutcomeRequest, CourierStop } from '@/shared/api/schema'
import { formatCurrency } from '@/shared/lib/format'
import { toCents } from '@/shared/lib/money'
import { cn } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { reasonLabel } from '../lib/messages'

const TOUCH = 'h-12 text-base'

interface StopCardProps {
  stop: CourierStop
  position: number
  /** Marcada aqui, sem a confirmação do servidor. */
  mark: CourierOutcomeRequest | undefined
  sending: boolean
  canSettle: boolean
  onChoose: (outcome: CourierOutcomeRequest['outcome']) => void
}

/** Uma parada por fazer, com tudo o que se usa na porta do cliente. */
export function StopCard({ stop, position, mark, sending, canSettle, onChoose }: StopCardProps) {
  const { customer, note, map_url: mapUrl } = stop
  const heading = `stop-${stop.delivery_id}`
  return (
    <li
      aria-labelledby={heading}
      className={cn('flex flex-col gap-3 rounded-lg border-2 bg-card p-4', mark && !sending ? 'border-negative' : 'border-foreground')}
    >
      <div className="flex flex-col gap-1">
        <h2 id={heading} className="text-lg font-semibold wrap-anywhere">
          {position}. {customer ? customer.name : 'Dados do cliente apagados'}
        </h2>
        <p className="text-lg wrap-anywhere">{customer ? customer.address : 'O prazo de guarda venceu. Fale com o restaurante.'}</p>
      </div>
      {note && <p className="rounded-md bg-warning/25 px-3 py-2 wrap-anywhere whitespace-pre-line">{note}</p>}
      <Amount stop={stop} />
      {(mapUrl || customer?.phone) && (
        <div className="grid grid-cols-2 gap-2">
          {mapUrl && (
            <Button asChild variant="outline" className={cn(TOUCH, 'border-foreground', !customer?.phone && 'col-span-2')}>
              <a href={mapUrl} target="_blank" rel="noopener noreferrer">
                <Map aria-hidden />
                Abrir no mapa
              </a>
            </Button>
          )}
          {customer?.phone && (
            <Button asChild variant="outline" className={cn(TOUCH, 'border-foreground', !mapUrl && 'col-span-2')}>
              <a href={`tel:${customer.phone.replace(/[^\d+]/g, '')}`} aria-label={`Ligar para ${customer.name}`}>
                <Phone aria-hidden />
                Ligar
              </a>
            </Button>
          )}
        </div>
      )}
      {mark ? (
        <MarkState mark={mark} sending={sending} />
      ) : (
        canSettle && (
          <div className="grid grid-cols-2 gap-2 border-t border-border pt-3">
            <Button variant="outline" className={cn(TOUCH, 'border-foreground px-2')} onClick={() => onChoose('not_delivered')}>
              Não entregue
            </Button>
            <Button className={cn(TOUCH, 'bg-foreground text-background hover:bg-foreground/90')} onClick={() => onChoose('delivered')}>
              Entregue
            </Button>
          </div>
        )
      )}
    </li>
  )
}

export function Amount({ stop }: { stop: CourierStop }) {
  return toCents(stop.amount_due) === 0 ? (
    <p className="text-lg font-semibold">Já está pago. Não cobre nada.</p>
  ) : (
    <p className="text-lg">
      Receber <strong className="tabular text-xl">{formatCurrency(stop.amount_due)}</strong>
    </p>
  )
}

const describe = (outcome: string | null, reason: Parameters<typeof reasonLabel>[0]) =>
  outcome === 'delivered' ? 'Entregue' : `Não entregue: ${reasonLabel(reason)?.toLowerCase() ?? 'sem motivo'}`

function MarkState({ mark, sending }: { mark: CourierOutcomeRequest; sending: boolean }) {
  const label = describe(mark.outcome, mark.outcome === 'not_delivered' ? mark.reason : null)
  return (
    <p className="flex items-center gap-2 border-t border-border pt-3 font-semibold">
      {sending && <Loader2 className="size-5 shrink-0 animate-spin" aria-hidden />}
      {sending ? `${label}. Enviando…` : `${label}. Ainda não enviado.`}
    </p>
  )
}

/** Uma parada marcada: o bastante para o entregador conferir. */
export function SettledStop({ stop, position }: { stop: CourierStop; position: number }) {
  return (
    <li className="flex flex-col gap-0.5 rounded-lg border border-input bg-card px-4 py-3">
      <span className="wrap-anywhere">
        {position}. {stop.customer ? `${stop.customer.name}, ${stop.customer.address}` : 'Dados do cliente apagados'}
      </span>
      <strong>{describe(stop.outcome, stop.not_delivered_reason)}</strong>
    </li>
  )
}
