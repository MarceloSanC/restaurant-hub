import { z } from 'zod'

/** Mesmo regex do backend (catálogo A.7): o servidor faz trim + minúsculas. */
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
// eslint-disable-next-line no-control-regex
const CONTROL_RE = /[\u0000-\u001f\u007f]/

const emailField = z
  .string()
  .trim()
  .min(1, 'Informe o e-mail.')
  .max(254, 'E-mail longo demais.')
  .regex(EMAIL_RE, 'Informe um e-mail válido, como nome@restaurante.com.')

/**
 * Limite do CLIENTE (A.7/A.9): o servidor só recusa nome vazio — sem teto de tamanho nem
 * checagem de caracteres de controle —, então a SPA impõe um teto razoável antes de enviar.
 */
export const RESTAURANT_NAME_MAX = 120

const restaurantNameField = z
  .string()
  .trim()
  .min(1, 'Informe o nome do restaurante.')
  .max(RESTAURANT_NAME_MAX, `O nome pode ter no máximo ${RESTAURANT_NAME_MAX} caracteres.`)
  .refine((value) => !CONTROL_RE.test(value), 'O nome não pode ter quebras de linha nem caracteres de controle.')

export const provisionSchema = z.object({ name: restaurantNameField, ownerEmail: emailField })
export type ProvisionValues = z.infer<typeof provisionSchema>

export const ownerEmailSchema = z.object({ email: emailField })
export type OwnerEmailValues = z.infer<typeof ownerEmailSchema>

/** Ids são strings opacas (UUID gerado pelo servidor): só exigimos que não haja espaço. */
export const inviteByIdSchema = z.object({
  restaurantId: z
    .string()
    .trim()
    .min(1, 'Informe o identificador do restaurante.')
    .max(100, 'Identificador longo demais.')
    .regex(/^\S+$/, 'O identificador não tem espaços.'),
  email: emailField,
})
export type InviteByIdValues = z.infer<typeof inviteByIdSchema>
