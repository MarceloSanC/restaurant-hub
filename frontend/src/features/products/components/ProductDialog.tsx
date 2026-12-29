import { zodResolver } from '@hookform/resolvers/zod'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import type { Product } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { productsApi, productsKeys } from '../api'
import { describeProduct, isVersionConflict, productErrorMessage } from '../messages'
import { PRODUCT_LIMITS, productSchema, type ProductValues } from '../schemas'

/** `product: null` cadastra um novo. */
export interface ProductTarget {
  product: Product | null
  /** O que já vem preenchido no cadastro novo. */
  draft?: { name: string; posCode: string }
}

const valuesOf = (product: Product | null, draft?: ProductTarget['draft']): ProductValues => ({
  name: product?.name ?? draft?.name ?? '',
  group: product?.group ?? '',
  posCode: product?.pos_code ?? draft?.posCode ?? '',
})

/** Cadastrar ou editar um produto. O formulário nasce de novo a cada abertura. */
export function ProductDialog({ target, ...props }: { target: ProductTarget | null } & Omit<FormProps, keyof ProductTarget>) {
  const { onClose } = props
  return (
    <Dialog open={target !== null} onOpenChange={(open) => !open && onClose()}>
      {target && (
        <DialogContent>
          <ProductForm {...target} {...props} />
        </DialogContent>
      )}
    </Dialog>
  )
}

interface FormProps extends ProductTarget {
  groups: string[]
  onClose: () => void
  onCreated?: (product: Product) => void
}

function ProductForm({ product, draft, groups, onClose, onCreated }: FormProps) {
  const queryClient = useQueryClient()
  const form = useForm<ProductValues>({ resolver: zodResolver(productSchema), defaultValues: valuesOf(product, draft) })
  // Lido no render: o react-hook-form só acompanha os campos alterados se alguém os lê.
  const { errors, isSubmitting, isDirty, dirtyFields: _tracked } = form.formState
  /** O cadastro sobre o qual se grava; troca quando outra pessoa salva no meio da edição. */
  const [base, setBase] = useState(product)
  const [conflict, setConflict] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  /**
   * Outra pessoa salvou antes. Relê o produto e deixa no formulário só o que esta pessoa digitou:
   * o campo em que ela não mexeu passa a ter o valor novo, senão salvar desfaria a edição alheia.
   */
  async function takeInTheOtherEdit(current: Product) {
    const fresh = await productsApi.reread(current.id)
    setBase(fresh)
    setConflict(true)
    form.reset(valuesOf(fresh), { keepDirtyValues: true })
  }

  async function submit(values: ProductValues) {
    setProblem(null)
    if (base && !isDirty) {
      onClose()
      return
    }
    const fields = { name: values.name, group: values.group || null, pos_code: values.posCode || null }
    try {
      const saved = base
        ? await productsApi.update(base.id, { ...fields, active: base.active, expected_version: base.version })
        : await productsApi.create(fields)
      toast.success(base ? `${saved.name} salvo.` : `${saved.name} cadastrado.`)
      void queryClient.invalidateQueries({ queryKey: productsKeys.all })
      onClose()
      if (!base) onCreated?.(saved)
    } catch (error) {
      if (base && isVersionConflict(error)) {
        void queryClient.invalidateQueries({ queryKey: productsKeys.all })
        try {
          await takeInTheOtherEdit(base)
        } catch (reload) {
          setProblem(`Outra pessoa mudou este produto, e não deu para ler como ele ficou. ${productErrorMessage(reload)}`)
        }
        return
      }
      setProblem(productErrorMessage(error))
    }
  }

  return (
    <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title={product ? 'Editar produto' : 'Novo produto'}
        description={product ? undefined : draft
            ? 'Código e nome vieram do caixa. Depois de cadastrar, você faz a ficha técnica dele.'
            : 'O que o restaurante vende. O cadastro vale para todas as unidades.'}
      />
      {conflict && base && (
        <Callout tone="warning" title="Outra pessoa mudou este produto enquanto você editava">
          <p>
            Agora ele está assim: <strong className="wrap-anywhere text-foreground">{base.name}</strong>, {describeProduct(base)}.
          </p>
          <p>O que você digitou continua abaixo. Salve para ficar com o seu, ou cancele para deixar como está.</p>
        </Callout>
      )}
      <FieldGroup>
        <Field id="product-name" label="Nome" error={errors.name?.message} required>
          {(aria) => (
            <Input
              autoFocus
              autoComplete="off"
              maxLength={PRODUCT_LIMITS.name}
              placeholder="Ex.: Pizza margherita"
              {...aria}
              {...form.register('name')}
            />
          )}
        </Field>
        <Field id="product-group" label="Grupo" description="Opcional. Junta os produtos na lista, como “Bebidas”." error={errors.group?.message}>
          {(aria) => (
            <>
              <Input
                autoComplete="off"
                list="product-groups"
                maxLength={PRODUCT_LIMITS.group}
                placeholder="Ex.: Pizzas"
                {...aria}
                {...form.register('group')}
              />
              <datalist id="product-groups">
                {groups.map((group) => (
                  <option key={group} value={group} />
                ))}
              </datalist>
            </>
          )}
        </Field>
        <Field
          id="product-pos-code"
          label="Código no caixa (PDV)"
          description="Opcional. Igual ao do caixa, com os zeros: 001 e 1 são códigos diferentes."
          error={errors.posCode?.message}
        >
          {(aria) => (
            <Input
              autoComplete="off"
              spellCheck={false}
              maxLength={PRODUCT_LIMITS.posCode}
              placeholder="Ex.: 001"
              {...aria}
              {...form.register('posCode')}
            />
          )}
        </Field>
      </FieldGroup>
      <FormError message={problem} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={isSubmitting}>
          {product ? 'Salvar produto' : 'Cadastrar produto'}
        </Button>
      </DialogFooter>
    </form>
  )
}
