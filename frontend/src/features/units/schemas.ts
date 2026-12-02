import { z } from 'zod'

// eslint-disable-next-line no-control-regex
const CONTROL_RE = /[\u0000-\u001f\u007f]/

/**
 * Limite do CLIENTE (catálogo A.7/A.9): o servidor só recusa nome vazio — sem teto de
 * tamanho nem checagem de caracteres de controle. Mesmo teto dos nomes de staff.
 */
export const UNIT_NAME_MAX = 120

const unitNameField = z
  .string()
  .trim()
  .min(1, 'Informe o nome da unidade.')
  .max(UNIT_NAME_MAX, `O nome pode ter no máximo ${UNIT_NAME_MAX} caracteres.`)
  .refine((value) => !CONTROL_RE.test(value), 'O nome não pode ter quebras de linha nem caracteres de controle.')

export const createUnitSchema = z.object({
  name: unitNameField,
  timezone: z.string().min(1, 'Escolha o fuso horário.'),
})
export type CreateUnitValues = z.infer<typeof createUnitSchema>

export const editUnitSchema = z.object({
  name: unitNameField,
  timezone: z.string().min(1, 'Escolha o fuso horário.'),
})
export type EditUnitValues = z.infer<typeof editUnitSchema>

/** Ids são strings opacas (UUID gerado pelo servidor): só exigimos que não haja espaço. */
export const existingUnitSchema = z.object({
  id: z
    .string()
    .trim()
    .min(1, 'Informe o identificador da unidade.')
    .max(100, 'Identificador longo demais.')
    .regex(/^\S+$/, 'O identificador não tem espaços.'),
  name: unitNameField,
})
export type ExistingUnitValues = z.infer<typeof existingUnitSchema>
