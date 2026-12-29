import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { createResend } from '@/shared/api/request-id'
import type { StockEntry, StockItem } from '@/shared/api/schema'
import { cn } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { addQuantities, formatQuantity, parseQuantity, QuantityInput, useRefreshStock } from '@/entities/inventory'
import { stockApi } from '../api'
import { movementErrorMessage, stockErrorMessage } from '../lib/messages'
import { NOTE_MAX } from '../schemas'

export type MovementKind = 'receipt' | 'loss' | 'count'

const COPY: Record<MovementKind, { title: string; hint: string; field: string; submit: string; note: string }> = {
  receipt: {
    title: 'Entrada',
    hint: 'O que chegou soma ao saldo.',
    field: 'Quanto chegou',
    submit: 'Lançar entrada',
    note: 'Ex.: compra na feira',
  },
  loss: {
    title: 'Perda',
    hint: 'O que estragou, quebrou ou sumiu sai do saldo.',
    field: 'Quanto se perdeu',
    submit: 'Lançar perda',
    note: 'Ex.: venceu',
  },
  count: {
    title: 'Contagem',
    hint: 'O saldo passa a ser o que você contou.',
    field: 'Quanto há agora',
    submit: 'Salvar contagem',
    note: 'Ex.: inventário do mês',
  },
}

export interface Movement {
  kind: MovementKind
  item: StockItem
}

/** Avisa o que ficou gravado; saldo negativo é aviso, não erro (stock-ledger §6). */
function announce({ kind, item }: Movement, entry: StockEntry) {
  const balance = formatQuantity(entry.balance_after, item.measure)
  const done =
    kind === 'count'
      ? `Contagem de ${item.name} salva: ${balance}.`
      : `${COPY[kind].title} de ${formatQuantity(entry.delta.replace('-', ''), item.measure)} em ${item.name}. Saldo: ${balance}.`
  if (entry.negative) toast.warning(`${done} Saldo negativo: falta lançar alguma entrada.`)
  else toast.success(done)
}

/** Entrada, perda ou contagem de um insumo. O formulário nasce de novo a cada abertura. */
export function MovementDialog({ unitId, movement, onClose }: { unitId: string; movement: Movement | null; onClose: () => void }) {
  return (
    <Dialog open={movement !== null} onOpenChange={(open) => !open && onClose()}>
      {movement && (
        <DialogContent size="sm">
          <MovementForm unitId={unitId} movement={movement} onClose={onClose} />
        </DialogContent>
      )}
    </Dialog>
  )
}

function MovementForm({ unitId, movement, onClose }: { unitId: string; movement: Movement; onClose: () => void }) {
  const { kind, item } = movement
  const copy = COPY[kind]
  const refresh = useRefreshStock()
  const [quantity, setQuantity] = useState('')
  const [note, setNote] = useState('')
  const [submitted, setSubmitted] = useState(false)

  const [resend] = useState(createResend)

  const parsed = parseQuantity(quantity, item.measure, { zeroAllowed: kind === 'count' })
  const typed = { quantity: parsed.ok ? parsed.value : null, note: note.trim() || null }
  const save = useMutation({
    mutationFn: (body: { quantity: string; note: string | null }) => {
      if (kind === 'count') return stockApi.count(unitId, item.ingredient_id, { counted_quantity: body.quantity, note: body.note })
      return resend(body, (request_id) => stockApi[kind](unitId, item.ingredient_id, { ...body, request_id }))
    },
    // Também na falha: se o lançamento entrou sem a resposta chegar, o saldo novo aparece.
    onSettled: refresh,
  })

  function submit(event: FormEvent) {
    event.preventDefault()
    setSubmitted(true)
    if (!parsed.ok || save.isPending) return
    save.mutate({ ...typed, quantity: parsed.value }, {
      onSuccess: (entry) => {
        announce(movement, entry)
        onClose()
      },
    })
  }

  const edited = JSON.stringify(save.variables) !== JSON.stringify(typed)
  const problem = kind === 'count' ? stockErrorMessage(save.error) : movementErrorMessage(save.error, edited)

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title={
          <span className="line-clamp-2 wrap-anywhere" title={item.name}>
            {copy.title}: {item.name}
          </span>
        }
        description={copy.hint}
      />
      <FieldGroup>
        <Field
          id="stock-quantity"
          label={copy.field}
          error={submitted && !parsed.ok ? parsed.problem : undefined}
          description={<Outcome movement={movement} value={parsed.ok ? parsed.value : null} />}
          required
        >
          {(aria) => (
            <QuantityInput autoFocus measure={item.measure} value={quantity} onChange={(e) => setQuantity(e.target.value)} {...aria} />
          )}
        </Field>
        <Field id="stock-note" label="Observação (opcional)">
          {(aria) => (
            <Input
              autoComplete="off"
              maxLength={NOTE_MAX}
              placeholder={copy.note}
              className="max-md:h-11 max-md:text-base"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              {...aria}
            />
          )}
        </Field>
      </FieldGroup>
      <FormError message={save.isError ? problem : null} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={save.isPending}>
          {copy.submit}
        </Button>
      </DialogFooter>
    </form>
  )
}

/** Saldo de agora e no que ele vira: quem errou uma casa decimal percebe antes de gravar. */
function Outcome({ movement: { kind, item }, value }: { movement: Movement; value: string | null }) {
  const now = `Saldo agora: ${formatQuantity(item.balance, item.measure)}`
  if (value === null) return <>{now}.</>
  if (kind === 'count') {
    const difference = addQuantities(value, item.balance, -1)
    return (
      <>
        {now} · {difference === 0 ? 'confere com o contado' : `diferença de ${formatQuantity(difference, item.measure, true)}`}.
      </>
    )
  }
  const after = addQuantities(item.balance, value, kind === 'loss' ? -1 : 1)
  return (
    <>
      {now} · depois:{' '}
      <span className={cn('font-medium', after < 0 ? 'text-negative' : 'text-foreground')}>{formatQuantity(after, item.measure)}</span>
    </>
  )
}
