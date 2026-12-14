import { z } from 'zod'

/** Mesmo teto do servidor: tolerância inteira de 0 a 120 minutos. */
export const TOLERANCE_MAX_MINUTES = 120

const tolerance = z
  .number({ error: 'Informe os minutos (0 para não tolerar).' })
  .int('Use minutos inteiros, sem casas decimais.')
  .min(0, 'A tolerância não pode ser negativa.')
  .max(TOLERANCE_MAX_MINUTES, `A tolerância pode ter no máximo ${TOLERANCE_MAX_MINUTES} minutos.`)

export const timeclockSettingsSchema = z.object({
  late_tolerance_minutes: tolerance,
  early_leave_tolerance_minutes: tolerance,
  auto_sync: z.boolean(),
})
export type TimeclockSettingsValues = z.infer<typeof timeclockSettingsSchema>
