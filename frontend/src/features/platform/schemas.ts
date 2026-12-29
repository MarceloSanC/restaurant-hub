import { z } from 'zod'
import { personNameField } from '@/shared/lib/person-name'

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

/** O teto do servidor (backend #451). Os caracteres de controle, só o cliente recusa. */
export const RESTAURANT_NAME_MAX = 120

const restaurantNameField = z
  .string()
  .trim()
  .min(1, 'Informe o nome do restaurante.')
  .max(RESTAURANT_NAME_MAX, `O nome pode ter no máximo ${RESTAURANT_NAME_MAX} caracteres.`)
  .refine((value) => !CONTROL_RE.test(value), 'O nome não pode ter quebras de linha nem caracteres de controle.')

export const provisionSchema = z.object({ name: restaurantNameField, ownerName: personNameField, ownerEmail: emailField })
export type ProvisionValues = z.infer<typeof provisionSchema>

export const inviteOwnerSchema = z.object({ name: personNameField, email: emailField })
export type InviteOwnerValues = z.infer<typeof inviteOwnerSchema>

export const ownerEmailSchema = z.object({ email: emailField })
export type OwnerEmailValues = z.infer<typeof ownerEmailSchema>
