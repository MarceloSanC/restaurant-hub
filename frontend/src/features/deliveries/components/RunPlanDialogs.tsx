import { useState, type FormEvent } from 'react'
import { errorMessage } from '@/shared/api/errors'
import type { Courier, Delivery, DeliveryRun } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FormError } from '@/shared/ui/field'
import type { Recent } from '../hooks'
import { failedAttempts, pickedDeliveries, runCandidates } from '../lib/runs'
import { RUN_STOPS_MAX } from '../schemas'
import { CandidatePicker } from './CandidatePicker'
import { CourierSelect } from './CourierSelect'

/** Lança o motivo da recusa, que aparece no diálogo; a releitura já aconteceu. */
type Save<T> = (value: T) => Promise<void>

function useSubmit(onClose: () => void) {
  const [pending, setPending] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  async function run(action: () => Promise<void>) {
    setPending(true)
    setProblem(null)
    try {
      await action()
      onClose()
    } catch (error) {
      setProblem(errorMessage(error))
      setPending(false)
    }
  }
  return { pending, problem, setProblem, run }
}

export function AddStopsDialog({ run, recent, onSave, onClose }: { run: DeliveryRun; recent: Recent; onSave: Save<Delivery[]>; onClose: () => void }) {
  const [picked, setPicked] = useState<string[]>([])
  const { pending, problem, setProblem, run: submitWith } = useSubmit(onClose)
  const candidates = runCandidates(recent)
  const chosen = pickedDeliveries(candidates, picked)
  const room = RUN_STOPS_MAX - run.stops.length

  function submit(event: FormEvent) {
    event.preventDefault()
    if (chosen.length === 0) return setProblem('Marque pelo menos uma entrega.')
    if (chosen.length > room) return setProblem(`Uma saída leva até ${RUN_STOPS_MAX} entregas: cabem mais ${room}.`)
    void submitWith(() => onSave(chosen))
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={submit} noValidate className="flex flex-col gap-4">
          <DialogHeader title="Incluir entregas" description="Elas entram no fim da saída, na ordem em que você marcar." />
          {recent.loading ? (
            <p role="status" className="text-sm text-muted-foreground">
              Carregando…
            </p>
          ) : candidates.length === 0 ? (
            <p className="text-sm text-muted-foreground">Nenhuma entrega esperando: todas já saíram ou estão em outra saída.</p>
          ) : (
            <CandidatePicker candidates={candidates} attempts={failedAttempts(recent.runs)} picked={picked} onChange={setPicked} />
          )}
          <FormError message={problem} />
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">{candidates.length === 0 ? 'Fechar' : 'Cancelar'}</Button>
            </DialogClose>
            {candidates.length > 0 && (
              <Button type="submit" pending={pending}>
                Incluir na saída
              </Button>
            )}
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function ChangeCourierDialog({ run, couriers, onSave, onClose }: { run: DeliveryRun; couriers: readonly Courier[]; onSave: Save<string>; onClose: () => void }) {
  const [courierId, setCourierId] = useState('')
  const { pending, problem, setProblem, run: submitWith } = useSubmit(onClose)
  const others = couriers.filter((courier) => courier.active && courier.courier_id !== run.courier_id)

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!courierId) return setProblem('Escolha quem leva.')
    void submitWith(() => onSave(courierId))
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="sm">
        <form onSubmit={submit} noValidate className="flex flex-col gap-4">
          <DialogHeader title="Trocar entregador" description="As paradas continuam as mesmas. Se já havia um link, ele para de funcionar: gere outro para o novo entregador." />
          {others.length === 0 ? (
            <p className="text-sm text-muted-foreground">Não há outro entregador ativo nesta unidade.</p>
          ) : (
            <Field id="run-new-courier" label="Quem leva agora" required>
              {(aria) => <CourierSelect couriers={others} value={courierId} onChange={setCourierId} {...aria} />}
            </Field>
          )}
          <FormError message={problem} />
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">{others.length === 0 ? 'Fechar' : 'Cancelar'}</Button>
            </DialogClose>
            {others.length > 0 && (
              <Button type="submit" pending={pending}>
                Trocar entregador
              </Button>
            )}
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
