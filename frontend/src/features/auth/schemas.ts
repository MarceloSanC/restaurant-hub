import { z } from 'zod'
import { newPasswordField, passwordLength, PASSWORD_MIN } from '@/shared/lib/password'

/** Mesmo regex do backend (A.7): trim + minúsculas no servidor. */
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

export const emailField = z
  .string()
  .trim()
  .min(1, 'Informe o e-mail.')
  .max(254, 'E-mail longo demais.')
  .regex(EMAIL_RE, 'Informe um e-mail válido, como nome@restaurante.com.')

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

/**
 * Força da senha para o medidor (0–3), só por COMPRIMENTO: o ASVS V2.1.9 desaconselha
 * premiar composição (maiúscula, símbolo); frase longa é a senha boa.
 */
export function passwordStrength(value: string): 0 | 1 | 2 | 3 {
  const length = passwordLength(value)
  if (length < PASSWORD_MIN) return 0
  if (length < 16) return 1
  if (length < 20) return 2
  return 3
}

/** Teto dos nomes no cadastro público (`billing/domain/entities/signup.py`, MAX_NAME_LENGTH). */
export const SIGNUP_NAME_MAX = 120

const signupName = (missing: string) => z.string().trim().min(1, missing).max(SIGNUP_NAME_MAX, `Use até ${SIGNUP_NAME_MAX} caracteres.`)

export const signupSchema = z.object({
  restaurantName: signupName('Digite o nome do restaurante.'),
  ownerName: signupName('Digite o seu nome.'),
  email: emailField,
  acceptsTerms: z.boolean().refine((accepted) => accepted, 'Para se cadastrar, é preciso aceitar os termos de uso.'),
})
export type SignupValues = z.infer<typeof signupSchema>
