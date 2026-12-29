import { useState, type FormEvent } from 'react'
import type { Delivery, NotDeliveredReason } from '@/shared/api/schema'
import { errorMessage } from '@/shared/api/errors'
import { formatCurrency } from '@/shared/lib/format'
import { toCents } from '@/shared/lib/money'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { RadioGroup, RadioItem } from '@/shared/ui/controls'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { FieldSet, FormError } from '@/shared/ui/field'
import { customerName, REASON_LABELS, REASONS } from '../lib/status'

export interface OutcomeTarget {
  delivery: Delivery
  /** `cancel` é o desfecho da que ainda não saiu. */
  kind: 'delivered' | 'not_delivered' | 'cancel'
  /** Está numa saída em montagem: cancelar a retira de lá. */
  inPlannedRun?: boolean
}

/**
 * Registrar o que houve com uma entrega. Não dá para desfazer, então toda ação confirma. Fica fora da
 * lista, que se atualiza sozinha e levaria o diálogo embora com a linha.
 */
export function OutcomeDialog({
  target,
  onSettle,
  onClose,
}: {
  target: OutcomeTarget | null
  /** Sem motivo, foi entregue. O que lança aparece no diálogo. */
  onSettle: (delivery: Delivery, reason: NotDeliveredReason | null) => Promise<void>
  onClose: () => void
}) {
  if (!target) return null
  const { delivery, kind } = target
  const name = customerName(delivery)
  if (kind === 'not_delivered') return <FailureDialog name={name} onSettle={(reason) => onSettle(delivery, reason)} onClose={onClose} />
  const cancel = kind === 'cancel'
  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={cancel ? `Cancelar a entrega de ${name}?` : `Marcar a entrega de ${name} como entregue?`}
      description={
        cancel
          ? `${target.inPlannedRun ? 'Ela sai da saída em montagem e fica' : 'Ela fica'} como não entregue, com o motivo “Cancelada”.`
          : `${toCents(delivery.amount_due) === 0 ? 'O pedido já estava pago.' : `O entregador recebeu ${formatCurrency(delivery.amount_due)}.`} Não dá para desfazer.`
      }
      confirmLabel={cancel ? 'Cancelar entrega' : 'Marcar como entregue'}
      cancelLabel={cancel ? 'Manter entrega' : 'Voltar'}
      tone={cancel ? 'destructive' : 'default'}
      onConfirm={() => onSettle(delivery, cancel ? 'cancelled' : null)}
    />
  )
}

function FailureDialog({ name, onSettle, onClose }: { name: string; onSettle: (reason: NotDeliveredReason) => Promise<void>; onClose: () => void }) {
  const [reason, setReason] = useState<NotDeliveredReason | null>(null)
  const [missing, setMissing] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setMissing(reason === null)
    if (reason === null) return
    setPending(true)
    setProblem(null)
    try {
      await onSettle(reason)
      onClose()
    } catch (error) {
      setProblem(errorMessage(error))
      setPending(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="sm">
        <form onSubmit={submit} noValidate className="flex flex-col gap-4">
          <DialogHeader title={`Não entregue: ${name}`} description="O motivo fica registrado, e a entrega pode ir em outra saída." />
          <FieldSet legend="O que houve?" error={missing ? 'Escolha o motivo.' : undefined}>
            <RadioGroup value={reason ?? ''} onValueChange={(value) => setReason(value as NotDeliveredReason)} aria-label="Motivo" className="gap-0">
              {REASONS.map((option) => (
                <label key={option} className="flex min-h-11 cursor-pointer items-center gap-3 rounded-md px-2 text-sm text-foreground hover:bg-muted">
                  <RadioItem value={option} />
                  {REASON_LABELS[option]}
                </label>
              ))}
            </RadioGroup>
          </FieldSet>
          <FormError message={problem} />
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Voltar</Button>
            </DialogClose>
            <Button type="submit" pending={pending}>
              Marcar como não entregue
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
