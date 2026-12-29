import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { Pencil, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import type { IngredientResponse, Measure, StockItem } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTrigger } from '@/shared/ui/dialog'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { Select } from '@/shared/ui/select'
import { MEASURES, useRefreshStock } from '@/entities/inventory'
import { stockApi } from '../api'
import { stockErrorMessage } from '../lib/messages'
import {
  INGREDIENT_NAME_MAX,
  newIngredientSchema,
  renameIngredientSchema,
  type NewIngredientValues,
  type RenameIngredientValues,
} from '../schemas'

/** Cadastra um insumo do restaurante. A medida não muda depois: ela dá sentido a todo o histórico. */
export function NewIngredientDialog({
  unitId,
  variant = 'default',
  onCreated,
}: {
  unitId: string
  variant?: 'default' | 'outline'
  onCreated?: (ingredient: IngredientResponse) => void
}) {
  const [open, setOpen] = useState(false)
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant={variant}>
          <Plus aria-hidden />
          Novo insumo
        </Button>
      </DialogTrigger>
      <DialogContent size="sm">
        <NewIngredientForm
          unitId={unitId}
          onDone={(ingredient) => {
            setOpen(false)
            onCreated?.(ingredient)
          }}
        />
      </DialogContent>
    </Dialog>
  )
}

function NewIngredientForm({ unitId, onDone }: { unitId: string; onDone: (ingredient: IngredientResponse) => void }) {
  const refresh = useRefreshStock()
  const form = useForm<NewIngredientValues>({ resolver: zodResolver(newIngredientSchema), defaultValues: { name: '', measure: '' } })
  const { errors } = form.formState
  const create = useMutation({
    mutationFn: ({ name, measure }: NewIngredientValues) => stockApi.createIngredient(unitId, { name, measure: measure as Measure }),
    onSuccess: refresh,
  })

  function submit(values: NewIngredientValues) {
    create.mutate(values, {
      onSuccess: (ingredient) => {
        toast.success(`Insumo ${ingredient.name} cadastrado.`)
        onDone(ingredient)
      },
    })
  }

  return (
    <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-4">
      <DialogHeader title="Novo insumo" description="O cadastro vale para todas as unidades do restaurante; o saldo é de cada uma." />
      <FieldGroup>
        <Field id="ingredient-name" label="Nome do insumo" error={errors.name?.message} required>
          {(aria) => (
            <Input
              autoFocus
              autoComplete="off"
              maxLength={INGREDIENT_NAME_MAX}
              placeholder="Ex.: Tomate italiano"
              {...aria}
              {...form.register('name')}
            />
          )}
        </Field>
        <Field
          id="ingredient-measure"
          label="Contado em"
          description="Não muda depois. Se errar, apague o insumo antes do primeiro lançamento e cadastre de novo."
          error={errors.measure?.message}
          required
        >
          {(aria) => (
            <Select {...aria} {...form.register('measure')}>
              <option value="">Escolha…</option>
              {MEASURES.map((measure) => (
                <option key={measure.value} value={measure.value}>
                  {measure.label}
                </option>
              ))}
            </Select>
          )}
        </Field>
      </FieldGroup>
      <FormError message={create.isError ? stockErrorMessage(create.error) : null} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={create.isPending}>
          Cadastrar insumo
        </Button>
      </DialogFooter>
    </form>
  )
}

/** Só o dono: o nome vale para todas as unidades (ADR 9.2.0002 do backend). */
export function RenameIngredientDialog({ item }: { item: StockItem }) {
  const [open, setOpen] = useState(false)
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm" className="h-9">
          <Pencil aria-hidden />
          Renomear
        </Button>
      </DialogTrigger>
      <DialogContent size="sm">
        <RenameForm item={item} onDone={() => setOpen(false)} />
      </DialogContent>
    </Dialog>
  )
}

function RenameForm({ item, onDone }: { item: StockItem; onDone: () => void }) {
  const refresh = useRefreshStock()
  const form = useForm<RenameIngredientValues>({ resolver: zodResolver(renameIngredientSchema), defaultValues: { name: item.name } })
  const rename = useMutation({
    mutationFn: ({ name }: RenameIngredientValues) => stockApi.renameIngredient(item.ingredient_id, name),
    onSuccess: refresh,
  })

  function submit(values: RenameIngredientValues) {
    if (values.name === item.name) {
      onDone()
      return
    }
    rename.mutate(values, {
      onSuccess: (ingredient) => {
        toast.success(`Insumo renomeado para ${ingredient.name}.`)
        onDone()
      },
    })
  }

  return (
    <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-4">
      <DialogHeader title="Renomear insumo" description="O novo nome aparece em todas as unidades do restaurante." />
      <Field id="ingredient-rename" label="Nome do insumo" error={form.formState.errors.name?.message} required>
        {(aria) => <Input autoFocus autoComplete="off" maxLength={INGREDIENT_NAME_MAX} {...aria} {...form.register('name')} />}
      </Field>
      <FormError message={rename.isError ? stockErrorMessage(rename.error) : null} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={rename.isPending}>
          Renomear insumo
        </Button>
      </DialogFooter>
    </form>
  )
}

export function DeleteIngredientDialog({ unitId, item, onDeleted }: { unitId: string; item: StockItem; onDeleted: () => void }) {
  const refresh = useRefreshStock()

  async function confirm() {
    try {
      await stockApi.deleteIngredient(unitId, item.ingredient_id)
    } catch (error) {
      throw new Error(stockErrorMessage(error), { cause: error })
    }
    toast.success(`Insumo ${item.name} apagado.`)
    onDeleted()
    refresh()
  }

  return (
    <ConfirmDialog
      trigger={
        <Button variant="outline" size="sm" className="h-9">
          <Trash2 aria-hidden />
          Apagar
        </Button>
      }
      title={<span className="wrap-anywhere">Apagar o insumo {item.name}?</span>}
      description="Ele sai do cadastro de todas as unidades. Só dá para apagar um insumo que nunca teve lançamento."
      confirmLabel="Apagar insumo"
      tone="destructive"
      onConfirm={confirm}
    />
  )
}
