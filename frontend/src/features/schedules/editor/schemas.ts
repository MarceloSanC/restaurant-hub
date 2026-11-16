import { z } from 'zod'
import { MAX_DEMAND_QUANTITY } from './batch'

/**
 * Validação do CLIENTE dos formulários do editor, espelhando os limites do domínio
 * (`TimeRange`, `DemandQuantity`): o 422 de schema do servidor é constante e não diz o campo.
 */
const TIME_RE = /^([01]\d|2[0-3]):[0-5]\d$/

const minutes = (label: string) =>
  z
    .number(`Informe ${label} em minutos (0 se não houver).`)
    .int('Use minutos inteiros.')
    .min(0, 'O intervalo não pode ser negativo.')

export const bandSchema = z.object({
  start: z.string().regex(TIME_RE, 'Informe o horário de início.'),
  end: z.string().regex(TIME_RE, 'Informe o horário de fim.'),
  breakMinutes: minutes('o intervalo'),
})
export type BandValues = z.infer<typeof bandSchema>

export const demandSchema = z.object({
  jobFunctionId: z.string().min(1, 'Escolha a função.'),
  quantity: z
    .number('Informe quantas pessoas.')
    .int('Use um número inteiro.')
    .min(0, 'A quantidade não pode ser negativa.')
    .max(MAX_DEMAND_QUANTITY, `No máximo ${MAX_DEMAND_QUANTITY} pessoas por demanda.`),
})
export type DemandValues = z.infer<typeof demandSchema>
