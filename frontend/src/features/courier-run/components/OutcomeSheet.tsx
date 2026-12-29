import { useState } from 'react'
import type { CourierOutcomeRequest, CourierStop, NotDeliveredReason } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { RadioGroup, RadioItem } from '@/shared/ui/controls'
import { Dialog, DialogClose, DialogContent, DialogHeader } from '@/shared/ui/dialog'
import { REASONS } from '../lib/messages'
import { Amount } from './StopCard'

export interface OutcomeTarget {
  stop: CourierStop
  outcome: CourierOutcomeRequest['outcome']
}

interface OutcomeSheetProps {
  target: OutcomeTarget | null
  onClose: () => void
  onConfirm: (stop: CourierStop, outcome: CourierOutcomeRequest) => void
}

/** A confirmação, no pé da tela, ao alcance do polegar: o desfecho não se desfaz. */
export function OutcomeSheet({ target, onClose, onConfirm }: OutcomeSheetProps) {
  return (
    <Dialog open={target !== null} onOpenChange={(open) => !open && onClose()}>
      {target && (
        <DialogContent className="top-auto bottom-0 left-0 w-full max-w-none translate-x-0 translate-y-0 rounded-b-none text-base sm:left-1/2 sm:max-w-lg sm:-translate-x-1/2">
          <Confirmation target={target} onConfirm={onConfirm} />
        </DialogContent>
      )}
    </Dialog>
  )
}

function Confirmation({ target: { stop, outcome }, onConfirm }: { target: OutcomeTarget; onConfirm: OutcomeSheetProps['onConfirm'] }) {
  const [reason, setReason] = useState<NotDeliveredReason | null>(null)
  const [missing, setMissing] = useState(false)
  const delivered = outcome === 'delivered'

  function confirm() {
    if (delivered) onConfirm(stop, { outcome: 'delivered' })
    else if (reason) onConfirm(stop, { outcome: 'not_delivered', reason })
    else setMissing(true)
  }

  return (
    <>
      <DialogHeader title={delivered ? 'Marcar como entregue?' : 'Por que não foi entregue?'} />
      {stop.customer && <p className="wrap-anywhere">{stop.customer.name}</p>}
      {delivered ? (
        <Amount stop={stop} />
      ) : (
        <RadioGroup
          aria-label="Motivo"
          className="gap-0"
          value={reason ?? ''}
          onValueChange={(value) => {
            setReason(value as NotDeliveredReason)
            setMissing(false)
          }}
        >
          {REASONS.map(([value, label]) => (
            <label key={value} htmlFor={`reason-${value}`} className="flex min-h-12 items-center gap-3 border-b border-border text-lg">
              <RadioItem id={`reason-${value}`} value={value} className="size-5 border-foreground" />
              {label}
            </label>
          ))}
        </RadioGroup>
      )}
      {missing && (
        <p role="alert" className="font-semibold text-negative">
          Escolha o motivo.
        </p>
      )}
      <p>Depois de marcar, não dá para desfazer.</p>
      <div className="flex flex-col gap-2">
        <Button className="h-12 bg-foreground text-base text-background hover:bg-foreground/90" onClick={confirm}>
          {delivered ? 'Marcar como entregue' : 'Marcar como não entregue'}
        </Button>
        <DialogClose asChild>
          <Button variant="outline" className="h-12 border-foreground text-base">
            Voltar
          </Button>
        </DialogClose>
      </div>
    </>
  )
}
