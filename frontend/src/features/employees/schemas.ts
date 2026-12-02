import { z } from 'zod'
import { DAY_PERIODS, type DayPeriod, type WorkloadProfile } from '@/shared/api/schema'
import { normalizeWeeklyHours, validateName } from '@/entities/staff'

/**
 * Validação do CLIENTE espelhando as regras do servidor (catálogo A.7): o 422 de schema
 * do backend é constante e não diz qual campo falhou, então o formulário precisa pegar
 * antes. Os campos são compartilhados entre o cadastro novo (um formulário só) e a aba
 * "Cadastro" do detalhe (uma seção por endpoint granular).
 */
const nameField = z.string().superRefine((value, ctx) => {
  const problem = validateName(value)
  if (problem) ctx.addIssue({ code: 'custom', message: problem })
})

const workloadShape = {
  workloadType: z.enum(['fixed', 'on_demand']),
  /** Texto digitado — aceita vírgula; só é exigido na jornada fixa. */
  weeklyHours: z.string(),
}

function refineWorkload(value: { workloadType: 'fixed' | 'on_demand'; weeklyHours: string }, ctx: z.RefinementCtx): void {
  if (value.workloadType !== 'fixed') return
  const hours = normalizeWeeklyHours(value.weeklyHours)
  if ('error' in hours) ctx.addIssue({ code: 'custom', path: ['weeklyHours'], message: hours.error })
}

const jobFunctionIdsField = z.array(z.string()).min(1, 'Escolha ao menos uma função.')
const shiftPreferenceField = z.array(z.enum(['morning', 'afternoon', 'night', 'overnight']))

export const nameSchema = z.object({ name: nameField })
export type NameValues = z.infer<typeof nameSchema>

export const workloadSchema = z.object(workloadShape).superRefine(refineWorkload)
export type WorkloadValues = z.infer<typeof workloadSchema>

export const jobFunctionsSchema = z.object({ jobFunctionIds: jobFunctionIdsField })
export type JobFunctionsValues = z.infer<typeof jobFunctionsSchema>

export const shiftPreferenceSchema = z.object({ shiftPreference: shiftPreferenceField })
export type ShiftPreferenceValues = z.infer<typeof shiftPreferenceSchema>

export const newEmployeeSchema = z
  .object({
    name: nameField,
    ...workloadShape,
    jobFunctionIds: jobFunctionIdsField,
    shiftPreference: shiftPreferenceField,
  })
  .superRefine(refineWorkload)
export type NewEmployeeValues = z.infer<typeof newEmployeeSchema>

/** Valores do formulário → perfil do fio (`weekly_hours` decimal com PONTO, em string). */
export function toWorkloadProfile(values: WorkloadValues): WorkloadProfile {
  if (values.workloadType === 'on_demand') return { type: 'on_demand' }
  const hours = normalizeWeeklyHours(values.weeklyHours)
  if ('error' in hours) throw new Error(hours.error)
  return { type: 'fixed', weekly_hours: hours.value }
}

/** Perfil do fio → valores do formulário (horas com vírgula, como a pessoa digita). */
export function fromWorkloadProfile(profile: WorkloadProfile): WorkloadValues {
  return profile.type === 'fixed'
    ? { workloadType: 'fixed', weeklyHours: profile.weekly_hours.replace('.', ',') }
    : { workloadType: 'on_demand', weeklyHours: '' }
}

/** Nenhum período marcado = `null` (sem preferência) — o servidor recusa `[]`. Ordem canônica. */
export function toShiftPreference(periods: readonly DayPeriod[]): DayPeriod[] | null {
  return periods.length === 0 ? null : DAY_PERIODS.filter((period) => periods.includes(period))
}

// ── login ───────────────────────────────────────────────────────────────────
/** Mesmo regex do backend (A.7): o servidor apara e passa para minúsculas. */
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

const emailField = z
  .string()
  .trim()
  .min(1, 'Informe o e-mail.')
  .max(254, 'E-mail longo demais.')
  .regex(EMAIL_RE, 'Informe um e-mail válido, como nome@restaurante.com.')

export const createLoginSchema = z.object({
  email: emailField,
  delivery: z.enum(['email', 'link']),
})
export type CreateLoginValues = z.infer<typeof createLoginSchema>

export const linkLoginSchema = z.object({ email: emailField })
export type LinkLoginValues = z.infer<typeof linkLoginSchema>

// ── indisponibilidade ───────────────────────────────────────────────────────
export const unavailabilitySchema = z.object({
  start: z.string().min(1, 'Informe o início.'),
  end: z.string().min(1, 'Informe o fim.'),
})
export type UnavailabilityValues = z.infer<typeof unavailabilitySchema>
