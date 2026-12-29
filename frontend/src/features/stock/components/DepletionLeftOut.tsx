import { CheckCircle2, ClipboardCheck, ClipboardList, Plus } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { NotDepleted, SalesDepletion } from '@/shared/api/schema'
import { formatDecimal, formatNumber } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { depletionPath, formatQuantity } from '@/entities/inventory'
import { newProductPath, type ProductsOrigin } from '@/entities/products'
import { useSession } from '@/entities/session'
import { isClosedByCount } from '../lib/depletion'
import { MovementDialog, type Movement } from './MovementDialog'

/** O que foi vendido e não saiu do estoque, pelo motivo, com o caminho até a tela que resolve cada um. */
export function DepletionLeftOut({ unitId, depletion }: { unitId: string; depletion: SalesDepletion }) {
  const { can } = useSession()
  const [movement, setMovement] = useState<Movement | null>(null)
  const noProduct = depletion.not_depleted.filter((item) => item.reason === 'no_product')
  const noRecipe = depletion.not_depleted.filter((item) => item.reason === 'no_recipe')
  const counted = depletion.ingredients.filter(isClosedByCount)
  const total = noProduct.length + noRecipe.length + counted.length
  const canFix = can('manage_products')
  const origin: ProductsOrigin = { returnTo: { path: depletionPath(unitId, depletion.day), label: 'Baixa do dia' } }

  return (
    <section aria-labelledby="depletion-left-out" className="flex flex-col gap-3">
      <h2 id="depletion-left-out" className="text-sm font-semibold">
        Ficou de fora <span className="tabular font-normal text-muted-foreground">{formatNumber(total)}</span>
      </h2>
      {total === 0 && (
        <p className="flex items-center gap-1.5 text-sm text-positive">
          <CheckCircle2 className="size-4 shrink-0" aria-hidden />
          Tudo o que foi vendido tem produto e ficha técnica.
        </p>
      )}
      {noProduct.length > 0 && (
        <Reason
          id="no-product"
          title="Código sem produto"
          count={noProduct.length}
          help={
            <>
              O caixa vendeu um código que nenhum produto tem. Cadastre o produto; se ele já existe com outro código, corrija-o em{' '}
              <Link to="/produtos" state={origin} className="font-medium text-foreground underline underline-offset-4">
                Produtos
              </Link>
              .
            </>
          }
        >
          {noProduct.map((item) => (
            <SoldRow key={item.product_code} item={item}>
              {canFix && (
                <Button asChild variant="outline" size="sm" className="h-9 shrink-0">
                  <Link to={newProductPath(item.product_code, item.product_name)} state={origin} aria-label={`Cadastrar produto ${item.product_name}`}>
                    <Plus aria-hidden />
                    Cadastrar
                  </Link>
                </Button>
              )}
            </SoldRow>
          ))}
        </Reason>
      )}
      {noRecipe.length > 0 && (
        <Reason
          id="no-recipe"
          title="Produto sem ficha técnica"
          count={noRecipe.length}
          help="Sem a ficha não se sabe o que cada porção gasta. Faça a ficha e volte para dar baixa ou refazer."
        >
          {noRecipe.map((item) => (
            <SoldRow key={item.product_code} item={item}>
              {canFix && item.product_id && (
                <Button asChild variant="outline" size="sm" className="h-9 shrink-0">
                  <Link to={`/produtos/${item.product_id}/ficha`} state={origin} aria-label={`Fazer a ficha de ${item.product_name}`}>
                    <ClipboardList aria-hidden />
                    Fazer ficha
                  </Link>
                </Button>
              )}
            </SoldRow>
          ))}
        </Reason>
      )}
      {counted.length > 0 && (
        <Reason
          id="counted"
          title="Insumo já contado"
          count={counted.length}
          help="A contagem veio depois da baixa ou depois deste dia, e o saldo dela é que vale: descontar a venda de novo tiraria a mesma quantidade duas vezes. Se a casa ainda vendia quando contou, o que saiu depois não está no saldo: conte de novo."
        >
          {counted.map((line) => (
            <li key={line.ingredient_id} className="flex items-center gap-3 px-3 py-2.5 text-sm sm:px-4">
              <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="font-medium wrap-anywhere">{line.name}</span>
                <span className="tabular text-xs text-muted-foreground">
                  Gasto na venda: {formatQuantity(line.consumed, line.measure)} · baixado: {formatQuantity(line.depleted, line.measure)} · saldo
                  agora: {formatQuantity(line.balance, line.measure)}
                </span>
              </div>
              <Button
                variant="outline"
                size="sm"
                className="h-9 shrink-0"
                aria-label={`Contar ${line.name} de novo`}
                onClick={() => setMovement({ kind: 'count', item: line })}
              >
                <ClipboardCheck aria-hidden />
                Contar
              </Button>
            </li>
          ))}
        </Reason>
      )}
      <MovementDialog unitId={unitId} movement={movement} onClose={() => setMovement(null)} />
    </section>
  )
}

function Reason({ id, title, count, help, children }: { id: string; title: string; count: number; help: ReactNode; children: ReactNode }) {
  const titleId = `left-out-${id}`
  return (
    <div className="flex flex-col rounded-lg border border-border bg-card shadow-xs">
      <div className="flex flex-col gap-1 border-b border-border px-3 py-3 sm:px-4">
        <h3 id={titleId} className="text-sm font-medium">
          {title} <span className="tabular font-normal text-muted-foreground">{formatNumber(count)}</span>
        </h3>
        <p className="text-xs text-muted-foreground">{help}</p>
      </div>
      <ul aria-labelledby={titleId} className="flex flex-col divide-y divide-border">
        {children}
      </ul>
    </div>
  )
}

function SoldRow({ item, children }: { item: NotDepleted; children: ReactNode }) {
  return (
    <li className="flex items-center gap-3 px-3 py-2.5 text-sm sm:px-4">
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="font-medium wrap-anywhere">{item.product_name}</span>
        <span className="tabular text-xs wrap-anywhere text-muted-foreground">
          Cód. {item.product_code} · quantidade {formatDecimal(item.quantity)}
        </span>
      </div>
      {children}
    </li>
  )
}
