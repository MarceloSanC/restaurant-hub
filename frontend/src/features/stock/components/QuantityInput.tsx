import type { ComponentProps } from 'react'
import type { Measure } from '@/shared/api/schema'
import { cn } from '@/shared/lib/utils'
import { Input } from '@/shared/ui/input'
import { UNIT_LABEL } from '../lib/quantity'

/** Campo de quantidade: teclado numérico com vírgula no celular e a medida escrita dentro do campo. */
export function QuantityInput({ measure, className, ...props }: { measure: Measure } & ComponentProps<'input'>) {
  return (
    <div className="relative">
      <Input
        inputMode="decimal"
        autoComplete="off"
        placeholder="0"
        // 16 px no celular: abaixo disso o iOS amplia a página ao focar o campo.
        className={cn('tabular pr-16 max-md:h-11 max-md:text-base', className)}
        {...props}
      />
      <span aria-hidden className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-muted-foreground">
        {UNIT_LABEL[measure]}
      </span>
    </div>
  )
}
