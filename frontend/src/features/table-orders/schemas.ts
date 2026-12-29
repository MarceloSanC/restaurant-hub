import { z } from 'zod'

/** Espelho dos limites do backend (`ordering/domain`). */
export const TABLE_NAME_MAX = 40

export const tableSchema = z.object({
  name: z.string().trim().min(1, 'Digite o nome ou o número da mesa.').max(TABLE_NAME_MAX, `Use até ${TABLE_NAME_MAX} caracteres.`),
})
export type TableValues = z.infer<typeof tableSchema>
