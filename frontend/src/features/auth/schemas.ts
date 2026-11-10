import { z } from 'zod'

/** Mesmo regex do backend (A.7): trim + minúsculas no servidor. */
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

export const emailField = z
  .string()
  .trim()
  .min(1, 'Informe o e-mail.')
  .max(254, 'E-mail longo demais.')
  .regex(EMAIL_RE, 'Informe um e-mail válido, como nome@restaurante.com.')

/**
 * Política de senha DO CLIENTE (ADR 0.0.0006): o backend não tem nenhuma — aceita até
 * senha vazia (catálogo A.2). Mínimo de 8 caracteres, com letra e número.
 */
export const PASSWORD_MIN = 8

export const newPasswordField = z
  .string()
  .min(PASSWORD_MIN, `A senha precisa ter pelo menos ${PASSWORD_MIN} caracteres.`)
  .max(128, 'A senha pode ter no máximo 128 caracteres.')
  .refine((v) => /[A-Za-zÀ-ÿ]/.test(v) && /\d/.test(v), 'Use ao menos uma letra e um número.')

export const loginSchema = z.object({
  email: emailField,
  password: z.string().min(1, 'Informe a senha.'),
})
export type LoginValues = z.infer<typeof loginSchema>

export const forgotSchema = z.object({ email: emailField })
export type ForgotValues = z.infer<typeof forgotSchema>

export const setPasswordSchema = z
  .object({
    password: newPasswordField,
    confirm: z.string(),
  })
  .refine((v) => v.password === v.confirm, { path: ['confirm'], message: 'As senhas não conferem.' })
export type SetPasswordValues = z.infer<typeof setPasswordSchema>

/** Força da senha para o medidor (0–3). */
export function passwordStrength(value: string): 0 | 1 | 2 | 3 {
  let score = 0
  if (value.length >= PASSWORD_MIN) score++
  if (value.length >= 12) score++
  if (/[^A-Za-z0-9]/.test(value) || (/[a-z]/.test(value) && /[A-Z]/.test(value))) score++
  return Math.min(score, 3) as 0 | 1 | 2 | 3
}
