import { z } from 'zod'
import type { Role } from '@/shared/api/schema'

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

/**
 * Política de senha DO CLIENTE — o backend não tem nenhuma (aceita até senha vazia,
 * catálogo A.2). OWASP ASVS 4.0.3 V2.1.1/V2.1.2/V2.1.9: mínimo de 12 caracteres, máximo
 * de 128 e NENHUMA regra de composição. Mesma regra de `features/auth` (uma feature não
 * importa outra, então a regra é duplicada aqui).
 */
export const PASSWORD_MIN = 12
export const PASSWORD_MAX = 128

const passwordField = z
  .string()
  .min(PASSWORD_MIN, `A senha precisa ter pelo menos ${PASSWORD_MIN} caracteres.`)
  .max(PASSWORD_MAX, `A senha pode ter no máximo ${PASSWORD_MAX} caracteres.`)

/** Teto do cliente (A.9): listas gigantes de `unit_ids` derrubam o servidor com 500. */
export const MAX_UNITS = 50

export type NewUserMode = 'invite' | 'password'

export interface NewUserValues {
  email: string
  /** `''` = ainda não escolhido (o papel nunca vem pré-selecionado). */
  role: string
  unitIds: string[]
  /** Ids digitados à mão (um por linha) — só no modo live, sem listagem de unidades. */
  extraUnitIds: string
  password: string
  confirm: string
}

export interface AccessValues {
  role: string
  unitIds: string[]
}

export function parseExtraUnitIds(raw: string): string[] {
  return raw
    .split(/[\s,;]+/)
    .map((id) => id.trim())
    .filter(Boolean)
}

/** Unidades que vão no corpo: dono não leva unidade; o resto, a união sem duplicatas. */
export function resolveUnitIds(values: { role: string; unitIds: string[]; extraUnitIds?: string }): string[] {
  if (values.role === 'owner') return []
  return [...new Set([...values.unitIds, ...parseExtraUnitIds(values.extraUnitIds ?? '')])]
}

const NEEDS_UNIT_MESSAGE = 'Escolha ao menos uma unidade: você só concede acesso às unidades em que atua.'

function checkAccess(
  values: { role: string; unitIds: string[]; extraUnitIds?: string },
  actorRole: Role,
  grantable: readonly Role[],
  ctx: z.RefinementCtx,
): void {
  if (values.role === '') {
    ctx.addIssue({ code: 'custom', path: ['role'], message: 'Escolha o papel.' })
    return
  }
  if (!grantable.includes(values.role as Role)) {
    ctx.addIssue({ code: 'custom', path: ['role'], message: 'Você não pode conceder este papel.' })
    return
  }
  const unitIds = resolveUnitIds(values)
  if (values.role !== 'owner' && actorRole !== 'owner' && unitIds.length === 0) {
    ctx.addIssue({ code: 'custom', path: ['unitIds'], message: NEEDS_UNIT_MESSAGE })
  }
  if (unitIds.length > MAX_UNITS) {
    ctx.addIssue({ code: 'custom', path: ['unitIds'], message: `Escolha no máximo ${MAX_UNITS} unidades.` })
  }
  if (parseExtraUnitIds(values.extraUnitIds ?? '').some((id) => id.length > 100 || CONTROL_RE.test(id))) {
    ctx.addIssue({ code: 'custom', path: ['extraUnitIds'], message: 'Há um identificador de unidade inválido.' })
  }
}

/** Esquema do formulário de novo usuário — depende do fluxo (convite × senha) e de quem concede. */
export function buildNewUserSchema(mode: NewUserMode, actorRole: Role, grantable: readonly Role[]) {
  return z
    .object({
      email: emailField,
      role: z.string(),
      unitIds: z.array(z.string()),
      extraUnitIds: z.string(),
      password: mode === 'password' ? passwordField : z.string(),
      confirm: z.string(),
    })
    .superRefine((values, ctx) => {
      if (mode === 'password' && values.password !== values.confirm) {
        ctx.addIssue({ code: 'custom', path: ['confirm'], message: 'As senhas não conferem.' })
      }
      checkAccess(values, actorRole, grantable, ctx)
    })
}

/** Esquema da edição de acesso (papel + unidades). */
export function buildAccessSchema(actorRole: Role, grantable: readonly Role[]) {
  return z
    .object({ role: z.string(), unitIds: z.array(z.string()) })
    .superRefine((values, ctx) => checkAccess(values, actorRole, grantable, ctx))
}
