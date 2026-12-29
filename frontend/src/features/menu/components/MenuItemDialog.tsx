import { zodResolver } from '@hookform/resolvers/zod'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { Link } from 'react-router-dom'
import type { MenuItem } from '@/shared/api/schema'
import { formatCurrency, formatDecimal } from '@/shared/lib/format'
import { parseAmount } from '@/shared/lib/money'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Switch } from '@/shared/ui/controls'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FieldGroup, FormError, Label } from '@/shared/ui/field'
import { Input, Textarea } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { menuApi, menuKeys } from '../api'
import { isMenuConflict, isOffered, menuErrorMessage } from '../model'
import { DESCRIPTION_MAX, menuItemSchema, type MenuItemValues } from '../schemas'

const valuesOf = (item: MenuItem): MenuItemValues => ({
  price: item.price === null ? '' : formatCurrency(item.price).replace(/^R\$\s*/, ''),
  description: item.description ?? '',
  position: String(item.position),
  onMenu: item.on_menu,
})

/** Os dados de cardápio de um produto. `null` fecha; o formulário nasce de novo a cada abertura. */
export function MenuItemDialog({ item, onClose }: { item: MenuItem | null; onClose: () => void }) {
  return (
    <Dialog open={item !== null} onOpenChange={(open) => !open && onClose()}>
      {item && (
        <DialogContent>
          <MenuItemForm item={item} onClose={onClose} />
        </DialogContent>
      )}
    </Dialog>
  )
}

function MenuItemForm({ item, onClose }: { item: MenuItem; onClose: () => void }) {
  const queryClient = useQueryClient()
  const form = useForm<MenuItemValues>({ resolver: zodResolver(menuItemSchema), defaultValues: valuesOf(item) })
  // Lido no render: o react-hook-form só acompanha os campos alterados se alguém os lê.
  const { errors, isSubmitting, dirtyFields: _tracked } = form.formState
  /** O cardápio sobre o qual se grava; troca quando outra pessoa salva no meio da edição. */
  const [base, setBase] = useState(item)
  const [conflict, setConflict] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  /** Outra pessoa salvou antes: relê e deixa no formulário só o que esta pessoa digitou. */
  async function takeInTheOtherEdit() {
    const fresh = (await menuApi.items()).find((i) => i.product_id === item.product_id)
    if (!fresh) throw new Error('Este produto não está mais à venda.')
    setBase(fresh)
    setConflict(true)
    form.reset(valuesOf(fresh), { keepDirtyValues: true })
  }

  async function submit(values: MenuItemValues) {
    setProblem(null)
    try {
      const saved = await menuApi.edit(item.product_id, {
        price: values.price === '' ? null : parseAmount(values.price),
        description: values.description || null,
        position: Number(values.position),
        on_menu: values.onMenu,
        expected_version: base.version,
      })
      toast.success(isOffered(saved) ? `${saved.name} salvo no cardápio.` : `${saved.name} salvo, fora do cardápio.`)
      void queryClient.invalidateQueries({ queryKey: menuKeys.all })
      onClose()
    } catch (error) {
      if (!isMenuConflict(error)) {
        setProblem(menuErrorMessage(error))
        return
      }
      void queryClient.invalidateQueries({ queryKey: menuKeys.all })
      try {
        await takeInTheOtherEdit()
      } catch (reload) {
        setProblem(`Outra pessoa mudou este item, e não deu para ler como ele ficou. ${menuErrorMessage(reload)}`)
      }
    }
  }

  return (
    <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title={`Cardápio: ${item.name}`}
        description={
          <>
            Vale em todas as unidades. Nome e grupo ({item.group ?? 'sem grupo'}) mudam no{' '}
            <Link to={`/produtos?q=${encodeURIComponent(item.name)}`} className="text-accent underline underline-offset-4">
              cadastro do produto
            </Link>
            .
          </>
        }
      />
      {conflict && (
        <Callout tone="warning" title="Outra pessoa mudou este item enquanto você editava">
          <p>
            Agora ele está {isOffered(base) ? 'no cardápio' : 'fora do cardápio'}, {base.price === null ? 'sem preço' : formatCurrency(base.price)},
            ordem {formatDecimal(base.position)}. O que você digitou continua abaixo: salve para ficar com o seu, ou cancele para deixar como está.
          </p>
        </Callout>
      )}
      <FieldGroup>
        <div className="flex min-h-9 items-center gap-2">
          <Controller
            control={form.control}
            name="onMenu"
            render={({ field }) => <Switch id="menu-on" ref={field.ref} checked={field.value} onBlur={field.onBlur} onCheckedChange={field.onChange} />}
          />
          <Label htmlFor="menu-on">No cardápio</Label>
        </div>
        <Field id="menu-price" label="Preço (R$)" description="Em branco, o produto não aparece. Cortesia é 0." error={errors.price?.message}>
          {(aria) => (
            <Input inputMode="decimal" autoComplete="off" placeholder="Ex.: 12,50" className="max-md:text-base" {...aria} {...form.register('price')} />
          )}
        </Field>
        <Field id="menu-description" label="Descrição" description="Opcional. É o que o cliente lê embaixo do nome." error={errors.description?.message}>
          {(aria) => (
            <Textarea
              maxLength={DESCRIPTION_MAX}
              placeholder="Ex.: Molho de tomate, muçarela e manjericão"
              className="max-md:text-base"
              {...aria}
              {...form.register('description')}
            />
          )}
        </Field>
        <Field
          id="menu-position"
          label="Ordem"
          description="O número menor vem primeiro; no empate, vale o nome. O grupo fica no lugar do primeiro produto dele."
          error={errors.position?.message}
        >
          {(aria) => <Input inputMode="numeric" autoComplete="off" className="w-28 max-md:text-base" {...aria} {...form.register('position')} />}
        </Field>
      </FieldGroup>
      <FormError message={problem} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={isSubmitting}>
          Salvar no cardápio
        </Button>
      </DialogFooter>
    </form>
  )
}
