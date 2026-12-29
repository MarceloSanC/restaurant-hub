import { z } from 'zod'

/** Limites do backend (`catalog/domain`), para o erro apontar o campo: o 422 do servidor não o diz. */
export const PRODUCT_LIMITS = { name: 120, group: 60, posCode: 60 } as const

const upTo = (max: number) => z.string().trim().max(max, `Use até ${max} caracteres.`)

export const productSchema = z.object({
  name: upTo(PRODUCT_LIMITS.name).min(1, 'Digite o nome do produto.'),
  group: upTo(PRODUCT_LIMITS.group),
  posCode: upTo(PRODUCT_LIMITS.posCode),
})
export type ProductValues = z.infer<typeof productSchema>
