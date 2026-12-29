import { z } from 'zod'
import { MEASURES } from '@/entities/inventory'

/** Teto do cliente: o backend não limita o nome do insumo, e uma lista não comporta mais que isto. */
export const INGREDIENT_NAME_MAX = 120
/** Espelho de `MAX_NOTE_LENGTH` do backend. */
export const NOTE_MAX = 500

const name = z
  .string()
  .trim()
  .min(1, 'Digite o nome do insumo.')
  .max(INGREDIENT_NAME_MAX, `Use até ${INGREDIENT_NAME_MAX} caracteres.`)

export const renameIngredientSchema = z.object({ name })
export type RenameIngredientValues = z.infer<typeof renameIngredientSchema>

export const newIngredientSchema = z.object({
  name,
  measure: z.string().refine((value) => MEASURES.some((m) => m.value === value), 'Escolha como o insumo é contado.'),
})
export type NewIngredientValues = z.infer<typeof newIngredientSchema>
