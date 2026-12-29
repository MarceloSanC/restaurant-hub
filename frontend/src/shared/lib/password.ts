import { z } from 'zod'

/**
 * Regra da senha nova, a mesma do servidor (`NewPassword`, ADR 0.0.0038 do backend): só o comprimento, sem
 * regra de composição. Vale ao DEFINIR senha; o login aceita a que a conta já tem. Mudam juntos.
 */
export const PASSWORD_MIN = 12
export const PASSWORD_MAX = 128

/** Em caracteres, como o servidor conta: um emoji é um, e não as duas unidades de `length`. */
export const passwordLength = (value: string): number => [...value].length

export const newPasswordField = z
  .string()
  .refine((value) => passwordLength(value) >= PASSWORD_MIN, `A senha precisa ter pelo menos ${PASSWORD_MIN} caracteres.`)
  .refine((value) => passwordLength(value) <= PASSWORD_MAX, `A senha pode ter no máximo ${PASSWORD_MAX} caracteres.`)
