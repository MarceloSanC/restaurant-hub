import { z } from 'zod'
import { validateName } from '@/entities/staff'

/**
 * Nome de função: mesmas regras do servidor (não vazio, sem NUL) + o teto do cliente.
 * O servidor guarda o nome verbatim; a SPA apara as pontas antes de enviar para não
 * criar "Caixa" e "Caixa " como funções diferentes.
 */
export const jobFunctionNameSchema = z.object({
  name: z.string().superRefine((value, ctx) => {
    const problem = validateName(value, 'O nome da função')
    if (problem) ctx.addIssue({ code: 'custom', message: problem })
  }),
})

export type JobFunctionNameValues = z.infer<typeof jobFunctionNameSchema>
