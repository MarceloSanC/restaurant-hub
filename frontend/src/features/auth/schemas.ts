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
 * Política de senha DO CLIENTE (ADR 0.0.0002): o backend não tem nenhuma — aceita até
 * senha vazia (catálogo A.2). OWASP ASVS 4.0.3: mínimo de 12 (V2.1.1), aceitar até 128
 * (V2.1.2) e NENHUMA regra de composição (V2.1.9). Vale só ao DEFINIR senha; o login
 * aceita a senha que a conta já tem.
 */
export const PASSWORD_MIN = 12
export const PASSWORD_MAX = 128

export const newPasswordField = z
  .string()
  .min(PASSWORD_MIN, `A senha precisa ter pelo menos ${PASSWORD_MIN} caracteres.`)
  .max(PASSWORD_MAX, `A senha pode ter no máximo ${PASSWORD_MAX} caracteres.`)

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
  if (value.length < PASSWORD_MIN) return 0
  if (value.length < 16) return 1
  if (value.length < 20) return 2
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
