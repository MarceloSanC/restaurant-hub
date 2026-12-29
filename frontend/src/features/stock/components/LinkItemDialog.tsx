import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import type { IngredientResponse, InvoiceItemPreview, Measure } from '@/shared/api/schema'
import { formatDecimal } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { Select } from '@/shared/ui/select'
import { convertSold, fitsLedger, formatQuantity, parseFactor, QuantityInput, useRefreshStock, useStock } from '@/entities/inventory'
import { stockApi } from '../api'
import { stockErrorMessage } from '../lib/messages'
import { NewIngredientDialog } from './IngredientDialogs'

interface LinkItemDialogProps {
  unitId: string
  supplierTaxId: string
  item: InvoiceItemPreview | null
  onClose: () => void
  /** A ligação mudou: a nota precisa ser conferida de novo. */
  onLinked: () => Promise<unknown>
}

/** Diz a qual insumo o item do fornecedor corresponde, e quanto dele vem em cada unidade vendida. */
export function LinkItemDialog({ item, onClose, ...rest }: LinkItemDialogProps) {
  return (
    <Dialog open={item !== null} onOpenChange={(open) => !open && onClose()}>
      {item && (
        <DialogContent>
          <LinkForm key={item.item_number} item={item} onClose={onClose} {...rest} />
        </DialogContent>
      )}
    </Dialog>
  )
}

/** Como os fornecedores escrevem a unidade que já é a do insumo: aí o fator é 1. */
const SAME_UNIT: Record<Measure, readonly string[]> = {
  kg: ['KG', 'KILO', 'QUILO'],
  g: ['G', 'GR'],
  l: ['L', 'LT', 'LITRO'],
  ml: ['ML'],
  piece: ['UN', 'UND', 'UNID', 'PC', 'PÇ', 'PEÇA'],
}
const suggestedFactor = (itemUnit: string, measure: Measure) => (SAME_UNIT[measure].includes(itemUnit.toUpperCase()) ? '1' : '')
const asTyped = (factor: string) => factor.replace(/\.?0+$/, '').replace('.', ',')

function LinkForm({ unitId, supplierTaxId, item, onClose, onLinked }: Omit<LinkItemDialogProps, 'item'> & { item: InvoiceItemPreview }) {
  const stock = useStock(unitId, true)
  const refresh = useRefreshStock()
  const [chosen, setChosen] = useState<IngredientResponse | null>(item.ingredient)
  const [text, setText] = useState(item.factor ? asTyped(item.factor) : '')
  const [submitted, setSubmitted] = useState(false)

  const listed = stock.data ?? []
  // O recém-cadastrado aparece antes de a lista ser relida.
  const options = chosen && !listed.some((i) => i.ingredient_id === chosen.ingredient_id) ? [chosen, ...listed] : listed

  const factor = parseFactor(text)
  const entering = chosen && factor.ok ? convertSold(item.sold_quantity, factor.value, chosen.measure) : null
  const fits = entering !== null && fitsLedger(entering)

  const link = useMutation({
    mutationFn: async (body: { ingredient_id: string; factor: string }) => {
      await stockApi.linkSupplierItem(unitId, {
        supplier_tax_id: supplierTaxId,
        item_code: item.item_code,
        item_unit: item.item_unit,
        ...body,
      })
      await onLinked()
    },
  })

  function choose(ingredient: IngredientResponse | null) {
    if (ingredient?.measure !== chosen?.measure) setText(ingredient ? suggestedFactor(item.item_unit, ingredient.measure) : '')
    setChosen(ingredient)
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (link.isPending) return
    setSubmitted(true)
    if (!chosen || !factor.ok || !fits) {
      document.getElementById(chosen ? 'link-factor' : 'link-ingredient')?.focus()
      return
    }
    link.mutate(
      { ingredient_id: chosen.ingredient_id, factor: factor.value },
      {
        onSuccess: () => {
          toast.success(`Item ligado a ${chosen.name}.`)
          onClose()
        },
        onError: refresh,
      },
    )
  }

  const factorProblem = !factor.ok ? factor.problem : !fits ? 'Com esse número, a quantidade não cabe no estoque. Confira.' : undefined

  return (
    <div className="flex flex-col gap-4">
      <DialogHeader
        title="Ligar item a um insumo"
        description={
          <>
            <span className="block font-medium wrap-anywhere text-foreground">{item.description}</span>
            Vale também para as próximas notas deste fornecedor nesta unidade. Notas já lançadas não mudam.
          </>
        }
      />
      {/* O "novo insumo" fica fora do formulário: o envio dele borbulharia até este. */}
      <form id="link-form" onSubmit={submit} noValidate>
        <FieldGroup>
          <Field id="link-ingredient" label="Insumo" error={submitted && !chosen ? 'Escolha o insumo.' : undefined} required>
            {(aria) => (
              <Select
                className="max-md:h-11 max-md:text-base"
                value={chosen?.ingredient_id ?? ''}
                onChange={(event) => choose(options.find((i) => i.ingredient_id === event.target.value) ?? null)}
                {...aria}
              >
                <option value="">{stock.isPending ? 'Carregando…' : 'Escolha…'}</option>
                {options.map((i) => (
                  <option key={i.ingredient_id} value={i.ingredient_id}>
                    {i.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          {chosen && (
            <Field
              id="link-factor"
              label={
                <span className="leading-snug wrap-anywhere">
                  Quanto de {chosen.name} vem em 1 {item.item_unit}?
                </span>
              }
              error={submitted ? factorProblem : undefined}
              required
            >
              {(aria) => <QuantityInput measure={chosen.measure} value={text} onChange={(event) => setText(event.target.value)} {...aria} />}
            </Field>
          )}
        </FieldGroup>
      </form>
      {chosen && entering !== null && fits && (
        <p className="text-sm" aria-live="polite">
          {formatDecimal(item.sold_quantity, 4)} {item.item_unit} na nota ={' '}
          <strong className="tabular">{formatQuantity(entering, chosen.measure)}</strong> no estoque.
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
        Não achou o insumo?
        <NewIngredientDialog unitId={unitId} variant="outline" onCreated={choose} />
      </div>
      <FormError message={link.isError ? stockErrorMessage(link.error) : stock.isError ? stockErrorMessage(stock.error) : null} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" form="link-form" pending={link.isPending}>
          Ligar item
        </Button>
      </DialogFooter>
    </div>
  )
}
