import { MapPin, Phone, StickyNote } from 'lucide-react'
import type { Delivery } from '@/shared/api/schema'

/** Endereço, telefone e observação: o que o entregador precisa saber. Vazio depois do prazo de guarda. */
export function CustomerLines({ delivery: { customer, note }, mapUrl }: { delivery: Pick<Delivery, 'customer' | 'note'>; mapUrl?: string | null }) {
  if (!customer) return <p className="text-sm text-muted-foreground">Os dados do cliente foram apagados, 90 dias depois da entrega.</p>
  return (
    <ul className="flex flex-col gap-1 text-sm text-muted-foreground [&_svg]:mt-0.5 [&_svg]:size-4 [&_svg]:shrink-0">
      <li className="flex gap-2">
        <MapPin aria-hidden />
        <span className="min-w-0 wrap-anywhere">
          <span className="sr-only">Endereço: </span>
          {customer.address}
          {mapUrl && (
            <>
              {' '}
              <a href={mapUrl} target="_blank" rel="noopener noreferrer" className={INLINE_LINK} aria-label={`Abrir no mapa o endereço de ${customer.name}`}>
                Abrir no mapa
              </a>
            </>
          )}
        </span>
      </li>
      {customer.phone && (
        <li className="flex gap-2">
          <Phone aria-hidden />
          <a href={`tel:${customer.phone.replace(/[^\d+]/g, '')}`} className={INLINE_LINK} aria-label={`Ligar para ${customer.name}: ${customer.phone}`}>
            {customer.phone}
          </a>
        </li>
      )}
      {note && (
        <li className="flex gap-2">
          <StickyNote aria-hidden />
          <span className="min-w-0 wrap-anywhere whitespace-pre-line">
            <span className="sr-only">Observação: </span>
            {note}
          </span>
        </li>
      )}
    </ul>
  )
}

const INLINE_LINK =
  'rounded-sm font-medium text-accent underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden'
