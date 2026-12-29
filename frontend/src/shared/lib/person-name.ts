import { z } from 'zod'

/** Teto do nome da conta no backend (ADR 0.0.0039). */
export const PERSON_NAME_MAX = 120

/** O nome da pessoa na conta, opcional: em branco vai como `null`. */
export const personNameField = z.string().trim().max(PERSON_NAME_MAX, `Use até ${PERSON_NAME_MAX} caracteres.`)
