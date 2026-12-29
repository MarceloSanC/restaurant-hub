import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import type { ReorderPoint, StockItem } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { formatQuantity, parseQuantity, QuantityInput, toTyped, useRefreshStock } from '@/entities/inventory'
import { stockApi } from '../api'
import { stockErrorMessage } from '../lib/messages'

export interface ReorderTarget {
  item: Pick<StockItem, 'ingredient_id' | 'name' | 'measure' | 'balance'>
  /** O ponto de agora; `null` = ainda sem ponto. */
  point: string | null
}

/** Definir, mudar ou tirar o ponto de reposição de um insumo nesta unidade. */
export function ReorderPointDialog({ unitId, target, onClose }: { unitId: string; target: ReorderTarget | null; onClose: () => void }) {
  return (
    <Dialog open={target !== null} onOpenChange={(open) => !open && onClose()}>
      {target && (
        <DialogContent size="sm">
          <ReorderPointForm unitId={unitId} target={target} onClose={onClose} />
        </DialogContent>
      )}
    </Dialog>
  )
}

function ReorderPointForm({ unitId, target: { item, point }, onClose }: { unitId: string; target: ReorderTarget; onClose: () => void }) {
  const refresh = useRefreshStock()
  const [text, setText] = useState(point === null ? '' : toTyped(point))
  const [submitted, setSubmitted] = useState(false)
  const parsed = parseQuantity(text, item.measure, { zeroAllowed: true })

  /** `null` tira o ponto. */
  const save = useMutation({
    mutationFn: async (quantity: string | null): Promise<ReorderPoint | null> => {
      if (quantity !== null) return stockApi.setReorderPoint(unitId, item.ingredient_id, { quantity })
      await stockApi.clearReorderPoint(unitId, item.ingredient_id)
      return null
    },
    onSuccess: (saved) => {
      if (saved === null) toast.success(`${item.name} ficou sem ponto de reposição.`)
      else {
        const done = `Ponto de ${item.name}: ${formatQuantity(saved.reorder_point, item.measure)}.`
        if (saved.reached) toast.warning(`${done} O saldo já está nele: precisa repor.`)
        else toast.success(done)
      }
      onClose()
    },
    onSettled: refresh,
  })

  function submit(event: FormEvent) {
    event.preventDefault()
    setSubmitted(true)
    if (parsed.ok && !save.isPending) save.mutate(parsed.value)
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title={
          <span className="line-clamp-2 wrap-anywhere" title={item.name}>
            Ponto de reposição: {item.name}
          </span>
        }
        description="O saldo em que está na hora de comprar mais. Vale só para esta unidade."
      />
      <Field
        id="reorder-point"
        label="Repor quando o saldo chegar a"
        error={submitted && !parsed.ok ? parsed.problem : undefined}
        description={`Saldo agora: ${formatQuantity(item.balance, item.measure)}. Zero vale: é avisar quando acabar.`}
        required
      >
        {(aria) => <QuantityInput autoFocus measure={item.measure} value={text} onChange={(event) => setText(event.target.value)} {...aria} />}
      </Field>
      <FormError message={save.isError ? stockErrorMessage(save.error) : null} />
      <DialogFooter>
        {point !== null && (
          <Button variant="ghost" className="sm:mr-auto" disabled={save.isPending} onClick={() => save.mutate(null)}>
            Tirar ponto
          </Button>
        )}
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={save.isPending}>
          Salvar ponto
        </Button>
      </DialogFooter>
    </form>
  )
}
