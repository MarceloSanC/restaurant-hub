import type { ConfirmSignupResponse, SignupAvailability } from '@/shared/api/schema'
import { addDays, today } from '@/shared/lib/datetime'
import { getDb, type MockUser } from '../db'
import { accepted, asObject, conflict, created, HttpError, ok, str, unprocessable, type MockRouter } from '../http'
import { sendSetupLink } from './identity'

/**
 * Cadastro público — Stage 13.5 do backend: pedir responde o mesmo com ou sem conta (ADR 13.5.0002), e o
 * restaurante só nasce na confirmação (ADR 13.5.0001). O mock não tem o limite de tentativas (429).
 */
const BC = 'billing_error'
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
const NAME_MAX = 120
const TRIAL_DAYS = 14
const SETUP_TTL_MS = 72 * 60 * 60_000

/** Desligado, a rota não existe: o 404 do framework, sem `type`. */
function ensureOpen(): void {
  if (!getDb().billing.signup_enabled) throw new HttpError(404, { detail: 'Not Found' })
}

export function registerSignupHandlers(router: MockRouter): void {
  router.get('/signups/availability', () => {
    const { signup_enabled: open, terms_version: version } = getDb().billing
    return ok({ is_open: open, terms_version: open ? version : null } satisfies SignupAvailability)
  })

  router.post('/signups', (req) => {
    ensureOpen()
    const body = asObject(req.body)
    const [restaurantName, ownerName] = [str(body, 'restaurant_name'), str(body, 'owner_name')]
    const email = str(body, 'email').trim().toLowerCase()
    const terms = str(body, 'accepted_terms_version')
    const db = getDb()
    if (terms !== db.billing.terms_version) {
      throw conflict(BC, 'os termos de uso mudaram: leia e aceite a versão atual', { code: 'terms_version_outdated' })
    }
    const invalid = (reason: string) => unprocessable(BC, `cadastro inválido: ${reason}`, { code: 'invalid_signup' })
    if (!EMAIL_RE.test(email)) throw invalid('o e-mail não é válido')
    for (const name of [restaurantName, ownerName]) if (!name.trim() || name.length > NAME_MAX) throw invalid('confira os nomes')

    const taken = db.users.some((u) => u.email === email)
    const token = crypto.randomUUID().replace(/-/g, '')
    if (!taken) db.signups.push({ token, restaurant_name: restaurantName.trim(), owner_name: ownerName.trim(), email })
    db.outbox.unshift({
      id: crypto.randomUUID(),
      to: email,
      subject: 'Seu cadastro no Restaurant Hub',
      body: taken
        ? 'Recebemos um pedido de cadastro com este e-mail, que já tem conta. Nenhum restaurante novo foi criado.'
        : 'Recebemos o cadastro do seu restaurante. Confirme o e-mail e defina a sua senha pelo link.',
      link: taken ? null : `${window.location.origin}/confirmar-cadastro?token=${token}`,
      sent_at: new Date().toISOString(),
    })
    return accepted()
  })

  router.post('/signups/confirmations', (req) => {
    ensureOpen()
    const token = str(asObject(req.body), 'token')
    const db = getDb()
    const signup = db.signups.find((s) => s.token === token)
    if (!signup || db.users.some((u) => u.email === signup.email)) {
      throw unprocessable(BC, 'link de confirmação inválido ou vencido', { code: 'invalid_signup_link' })
    }
    db.signups = db.signups.filter((s) => s !== signup)
    const tenantId = crypto.randomUUID()
    const owner: MockUser = {
      id: crypto.randomUUID(),
      email: signup.email,
      name: signup.owner_name ?? null,
      role: 'owner',
      tenant_id: tenantId,
      unit_ids: [],
      password: null,
      status: 'pending',
    }
    db.restaurants.push({ id: tenantId, name: signup.restaurant_name })
    db.users.push(owner)
    db.subscriptions.push({
      tenant_id: tenantId,
      trial_ends_on: addDays(today(), TRIAL_DAYS),
      paid_through: null,
      billing_day: null,
      cancelled_on: null,
    })
    const response: ConfirmSignupResponse = { setup_link: sendSetupLink(owner, 'invitation', SETUP_TTL_MS) }
    return created(response)
  })
}
