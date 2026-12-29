import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import type { Product } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { toast } from '@/shared/ui/misc'
import { productsApi, productsKeys } from '../api'
import { describeProduct, isVersionConflict, productErrorMessage } from '../messages'

/** Desativa ou reativa. Produto não se apaga (ADR 9.1.0001 do backend): a venda de ontem ainda chega por ele. */
export function ProductStatusDialog({ product }: { product: Product }) {
  const queryClient = useQueryClient()
  /** O produto relido depois de um conflito: a segunda confirmação parte dele e não desfaz a outra edição. */
  const [reread, setReread] = useState<Product | null>(null)
  const { active, name } = product
  const refresh = () => void queryClient.invalidateQueries({ queryKey: productsKeys.all })

  async function confirm() {
    const base = reread ?? product
    try {
      await productsApi.update(base.id, {
        name: base.name,
        group: base.group,
        pos_code: base.pos_code,
        active: !active,
        expected_version: base.version,
      })
    } catch (error) {
      if (!isVersionConflict(error)) throw new Error(productErrorMessage(error), { cause: error })
      const fresh = await productsApi.reread(base.id)
      setReread(fresh)
      throw new Error(
        `Outra pessoa mudou este produto agora há pouco. Ele está assim: ${fresh.name}, ${describeProduct(fresh)}. Confirme de novo para ${active ? 'desativar' : 'reativar'}.`,
        { cause: error },
      )
    }
    toast.success(active ? `${name} desativado. Ele continua em “Mostrar desativados”.` : `${name} reativado.`)
    // Sem esperar: a lista nova inverteria o texto do diálogo antes de ele fechar.
    setReread(null)
    refresh()
  }

  return (
    <ConfirmDialog
      trigger={
        <Button variant="ghost" size="sm" className="h-9" aria-label={`${active ? 'Desativar' : 'Reativar'} ${name}`}>
          {active ? 'Desativar' : 'Reativar'}
        </Button>
      }
      title={<span className="wrap-anywhere">{active ? `Desativar ${name}?` : `Reativar ${name}?`}</span>}
      description={
        active
          ? 'Ele sai da lista de produtos à venda, sem apagar nada, e continua dono do código do caixa. Você pode reativar quando quiser.'
          : 'Ele volta para a lista de produtos à venda, com o mesmo nome, grupo e código.'
      }
      confirmLabel={active ? 'Desativar produto' : 'Reativar produto'}
      tone={active ? 'destructive' : 'default'}
      onConfirm={confirm}
      onDismiss={() => {
        setReread(null)
        refresh()
      }}
    />
  )
}
