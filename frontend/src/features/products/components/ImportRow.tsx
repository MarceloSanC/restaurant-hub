import { useState } from 'react'
import type { PosImportItem, Product } from '@/shared/api/schema'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Checkbox } from '@/shared/ui/controls'
import { Field } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { Select } from '@/shared/ui/select'
import type { Choice } from '../lib/pos-import'
import { PRODUCT_LIMITS } from '../schemas'

/** Dedo no celular: 44 px, e fonte de 16 px para o iPhone não dar zoom. */
const TOUCH = 'max-md:h-11 max-md:text-base'

interface ImportRowProps {
  item: PosImportItem
  choice: Choice
  /** Os produtos daqui sem código, a quem o do Eyemobile pode ser ligado. */
  candidates: readonly Product[]
  /** Os já escolhidos em outra linha. */
  taken: ReadonlySet<string>
  onChange: (code: string, change: Partial<Choice>) => void
}

/** Um produto novo do Eyemobile: entra ou não, e como. A decisão fica escrita mesmo com o ajuste fechado. */
export function ImportRow({ item, choice, candidates, taken, onChange }: ImportRowProps) {
  const [adjusting, setAdjusting] = useState(false)
  const code = item.pos_code
  const id = `pos-${code}`
  // Os de mesmo nome vieram na prévia: servem mesmo que a lista de produtos não carregue.
  const options = [...item.same_name, ...candidates.filter(({ id: other }) => !item.same_name.some((twin) => twin.id === other))]
  const target = options.find((product) => product.id === choice.productId)
  const twins = item.same_name.length

  return (
    <li className="flex flex-col gap-3 px-3 py-2">
      <div className="flex items-center gap-3">
        <label htmlFor={id} className="flex min-h-11 min-w-0 flex-1 items-center gap-3">
          <Checkbox id={id} checked={choice.picked} onCheckedChange={(checked) => onChange(code, { picked: checked === true })} />
          <span className="flex min-w-0 flex-1 flex-col text-sm">
            <span className="font-medium wrap-anywhere">
              {choice.name || item.name} <span className="tabular font-normal text-muted-foreground">Cód. {code}</span>
            </span>
            <span className="text-muted-foreground wrap-anywhere">
              {!choice.picked
                ? twins > 1
                  ? `Fica de fora: ${twins} produtos daqui têm este nome. Ajuste para escolher um.`
                  : 'Fica de fora'
                : target
                  ? `Liga a “${target.name}”, que só recebe o código`
                  : `Cadastra${choice.group ? ` no grupo ${choice.group}` : ' sem grupo'}${twins > 0 ? '. Já há um produto com este nome' : ''}`}
            </span>
          </span>
        </label>
        {!item.active && <Badge variant="outline">Desativado lá</Badge>}
        <Button variant="ghost" size="sm" className="h-11 md:h-9" aria-expanded={adjusting} aria-label={`Ajustar ${item.name}`} onClick={() => setAdjusting(!adjusting)}>
          {adjusting ? 'Fechar' : 'Ajustar'}
        </Button>
      </div>
      {adjusting && (
        <div className="grid grid-cols-1 gap-3 pb-2 md:grid-cols-3">
          <Field id={`${id}-target`} label="O que fazer">
            {(aria) => (
              <Select className={TOUCH} value={choice.productId} onChange={(event) => onChange(code, { productId: event.target.value, picked: true })} {...aria}>
                <option value="">Cadastrar um produto novo</option>
                {options.map((product) => (
                  <option key={product.id} value={product.id} disabled={product.id !== choice.productId && taken.has(product.id)}>
                    Ligar a {product.name}
                    {product.active ? '' : ' (desativado)'}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          {!choice.productId && (
            <>
              <Field id={`${id}-name`} label="Nome" error={choice.name.trim() === '' ? 'Digite o nome do produto.' : undefined}>
                {(aria) => (
                  <Input
                    className={TOUCH}
                    autoComplete="off"
                    maxLength={PRODUCT_LIMITS.name}
                    value={choice.name}
                    onChange={(event) => onChange(code, { name: event.target.value })}
                    {...aria}
                  />
                )}
              </Field>
              <Field id={`${id}-group`} label="Grupo (opcional)">
                {(aria) => (
                  <Input
                    className={TOUCH}
                    autoComplete="off"
                    list="import-groups"
                    maxLength={PRODUCT_LIMITS.group}
                    placeholder="Ex.: Bebidas"
                    value={choice.group}
                    onChange={(event) => onChange(code, { group: event.target.value })}
                    {...aria}
                  />
                )}
              </Field>
            </>
          )}
        </div>
      )}
    </li>
  )
}
