import { Minus, Plus, Trash2 } from 'lucide-react'
import { formatCurrency } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Input } from '@/shared/ui/input'
import { NOTE_MAX, QUANTITY_MAX, totalOf, type CheckedLine, type DraftLine, type LineProblem } from './draft'

const PROBLEM: Record<LineProblem, string> = { sold_out: 'Esgotado agora', off_menu: 'Saiu do cardápio' }

interface Props {
  lines: readonly CheckedLine[]
  /** `null` tira a linha. */
  onChange: (key: number, next: Partial<DraftLine> | null) => void
  /** O pedido já saiu, ou pode ter saído: mostra sem deixar mudar. */
  locked?: boolean
}

/** As linhas do pedido em montagem, com quantidade e observação. */
export function DraftLines({ lines, onChange, locked = false }: Props) {
  return (
    <ul aria-label="Itens do pedido" className="flex flex-col divide-y divide-border">
      {lines.map((line) => (
        <Line key={line.key} line={line} locked={locked} onChange={(next) => onChange(line.key, next)} />
      ))}
    </ul>
  )
}

function Line({ line, locked, onChange }: { line: CheckedLine; locked: boolean; onChange: (next: Partial<DraftLine> | null) => void }) {
  const { product, quantity, problem, priceWas } = line
  return (
    <li className="flex flex-col gap-2 py-3">
      <div className="flex items-start justify-between gap-2">
        <span className="min-w-0 flex-1 text-sm font-medium wrap-anywhere text-foreground">
          {product.name} {problem && <Badge variant="negative">{PROBLEM[problem]}</Badge>}
        </span>
        <span className="tabular text-sm text-muted-foreground">{formatCurrency(totalOf([line]))}</span>
      </div>
      {priceWas !== null && (
        <p className="text-sm font-medium text-warning-text">
          O preço mudou: era {formatCurrency(priceWas)}, agora é {formatCurrency(product.price)} cada.
        </p>
      )}
      {locked ? (
        <p className="text-sm wrap-anywhere text-muted-foreground">
          Quantidade: {quantity}
          {line.note.trim() && `. ${line.note.trim()}`}
        </p>
      ) : (
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="icon"
            aria-label={quantity === 1 ? `Tirar ${product.name}` : `Um a menos: ${product.name}`}
            onClick={() => onChange(quantity === 1 ? null : { quantity: quantity - 1 })}
          >
            {quantity === 1 ? <Trash2 aria-hidden /> : <Minus aria-hidden />}
          </Button>
          <output aria-label={`Quantidade: ${product.name}`} className="tabular w-8 text-center text-sm font-semibold text-foreground">
            {quantity}
          </output>
          <Button
            variant="outline"
            size="icon"
            aria-label={`Mais um: ${product.name}`}
            disabled={quantity >= QUANTITY_MAX || problem !== null}
            onClick={() => onChange({ quantity: quantity + 1 })}
          >
            <Plus aria-hidden />
          </Button>
          <Input
            aria-label={`Observação: ${product.name}`}
            autoComplete="off"
            maxLength={NOTE_MAX}
            placeholder="Observação, ex.: sem cebola"
            value={line.note}
            onChange={(event) => onChange({ note: event.target.value })}
            // 16 px no celular: abaixo disso o iOS amplia a página ao focar o campo.
            className="min-w-0 flex-1 max-md:text-base"
          />
        </div>
      )}
    </li>
  )
}
