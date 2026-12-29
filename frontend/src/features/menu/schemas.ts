import { z } from 'zod'
import { parseAmount } from '@/shared/lib/money'

/** Limites do backend (`catalog/domain`), para o erro apontar o campo. */
export const DESCRIPTION_MAX = 500
const PRICE = /^\d{1,5}(\.\d{1,2})?$/

export const menuItemSchema = z
  .object({
    price: z
      .string()
      .trim()
      .refine((v) => v === '' || PRICE.test(parseAmount(v)), 'Digite o preço em reais, como 12,50, até 99.999,99.'),
    description: z.string().trim().max(DESCRIPTION_MAX, `Use até ${DESCRIPTION_MAX} caracteres.`),
    position: z.string().trim().regex(/^\d{1,4}$/, 'Digite um número inteiro de 0 a 9999.'),
    onMenu: z.boolean(),
  })
  // O servidor aceitaria, mas o produto não apareceria, e ninguém saberia por quê.
  .refine((v) => !v.onMenu || v.price !== '', { path: ['price'], message: 'Digite o preço para pôr no cardápio. Cortesia é 0.' })
export type MenuItemValues = z.infer<typeof menuItemSchema>
