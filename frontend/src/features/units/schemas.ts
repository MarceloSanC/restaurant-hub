import { z } from 'zod'

// eslint-disable-next-line no-control-regex
const CONTROL_RE = /[\u0000-\u001f\u007f]/

/** O teto do servidor (backend #451). Os caracteres de controle, só o cliente recusa. */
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

export const renameUnitSchema = createUnitSchema.pick({ name: true })
export type RenameUnitValues = z.infer<typeof renameUnitSchema>

export const changeTimezoneSchema = createUnitSchema.pick({ timezone: true })
export type ChangeTimezoneValues = z.infer<typeof changeTimezoneSchema>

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
