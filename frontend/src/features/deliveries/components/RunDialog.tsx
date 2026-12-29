import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import type { Courier } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FieldSet, FormError } from '@/shared/ui/field'
import { deliveriesApi } from '../api'
import { useRefreshDeliveries, useSavedRun, type Recent } from '../hooks'
import { createErrorMessage, deliveriesErrorMessage, isStale } from '../lib/messages'
import { failedAttempts, pickedDeliveries, runCandidates, stopRequests } from '../lib/runs'
import { RUN_STOPS_MAX } from '../schemas'
import { CandidatePicker } from './CandidatePicker'
import { CourierSelect } from './CourierSelect'

interface RunDialogProps {
  unitId: string
  couriers: readonly Courier[]
  recent: Recent
  onClose: () => void
}

/** Montar uma saída: quem leva e o que leva, na ordem marcada. Criada, abre a tela dela. */
export function RunDialog({ open, ...props }: RunDialogProps & { open: boolean }) {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && props.onClose()}>
      {open && (
        <DialogContent>
          <RunForm {...props} />
        </DialogContent>
      )}
    </Dialog>
  )
}

function RunForm({ unitId, couriers, recent }: Omit<RunDialogProps, 'onClose'>) {
  const navigate = useNavigate()
  const refresh = useRefreshDeliveries(unitId)
  const saved = useSavedRun(unitId)
  const active = couriers.filter((courier) => courier.active)
  const [courierId, setCourierId] = useState(active.length === 1 ? (active[0]?.courier_id ?? '') : '')
  const [picked, setPicked] = useState<string[]>([])
  const [asked, setAsked] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const candidates = runCandidates(recent)
  const chosen = pickedDeliveries(candidates, picked)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setAsked(true)
    if (!courierId || chosen.length === 0 || chosen.length > RUN_STOPS_MAX) return
    setPending(true)
    setProblem(null)
    try {
      const run = await deliveriesApi.createRun(unitId, { courier_id: courierId, stops: stopRequests(chosen) })
      await saved(run)
      void navigate(`/u/${unitId}/entregas/saidas/${run.run_id}`)
    } catch (error) {
      if (isStale(error)) await refresh()
      setProblem(isStale(error) ? deliveriesErrorMessage(error) : createErrorMessage(error, 'a saída foi criada'))
      setPending(false)
    }
  }

  const blocked =
    active.length === 0 ? (
      <p className="text-sm text-muted-foreground">
        Nenhum entregador ativo.{' '}
        <Link to={`/u/${unitId}/entregas/entregadores`} className="font-medium text-accent underline-offset-4 hover:underline">
          Cadastrar entregador
        </Link>
      </p>
    ) : candidates.length === 0 ? (
      <p className="text-sm text-muted-foreground">Nenhuma entrega esperando: todas já saíram ou estão em outra saída. Crie uma em “Nova entrega”.</p>
    ) : null

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <DialogHeader title="Montar saída" description="Uma viagem de um entregador. Nada sai ainda: você confere e manda sair na tela seguinte." />
      {blocked ?? (
        <>
          <Field id="run-courier" label="Entregador" error={asked && !courierId ? 'Escolha quem leva.' : undefined} required>
            {(aria) => <CourierSelect couriers={couriers} value={courierId} onChange={setCourierId} {...aria} />}
          </Field>
          <FieldSet
            legend="Entregas"
            error={
              asked && chosen.length === 0
                ? 'Marque pelo menos uma entrega.'
                : chosen.length > RUN_STOPS_MAX
                  ? `Uma saída leva até ${RUN_STOPS_MAX} entregas.`
                  : undefined
            }
          >
            <CandidatePicker candidates={candidates} attempts={failedAttempts(recent.runs)} picked={picked} onChange={setPicked} />
          </FieldSet>
        </>
      )}
      <FormError message={problem} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">{blocked ? 'Fechar' : 'Cancelar'}</Button>
        </DialogClose>
        {!blocked && (
          <Button type="submit" pending={pending}>
            Montar saída
          </Button>
        )}
      </DialogFooter>
    </form>
  )
}
