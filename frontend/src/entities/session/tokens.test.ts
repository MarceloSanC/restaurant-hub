import { describe, expect, it } from 'vitest'
import { makeJwt } from '@/test/helpers'
import {
  clearSession,
  decodeClaims,
  isRefreshExpired,
  msUntilExpiry,
  readSession,
  SESSION_KEY,
  writeSession,
  type StoredSession,
} from './tokens'

const TOKENS = {
  access_token: 'acesso',
  refresh_token: 'renovacao',
  token_type: 'bearer',
  access_token_expires_at: '2026-11-10T12:15:00.000Z',
  refresh_token_expires_at: '2026-11-24T12:00:00.000Z',
}

describe('armazenamento da sessão', () => {
  it('writeSession converte o TokenResponse, grava em rh:session e devolve o que gravou', () => {
    const session = writeSession(TOKENS)
    expect(SESSION_KEY).toBe('rh:session')
    expect(session).toEqual({
      accessToken: 'acesso',
      refreshToken: 'renovacao',
      accessExpiresAt: '2026-11-10T12:15:00.000Z',
      refreshExpiresAt: '2026-11-24T12:00:00.000Z',
    })
    expect(JSON.parse(window.localStorage.getItem(SESSION_KEY) ?? '')).toEqual(session)
    expect(readSession()).toEqual(session)
  })

  it('sem sessão gravada, readSession devolve null', () => {
    expect(readSession()).toBeNull()
  })

  it('clearSession apaga a sessão', () => {
    writeSession(TOKENS)
    clearSession()
    expect(readSession()).toBeNull()
    expect(window.localStorage.getItem(SESSION_KEY)).toBeNull()
  })

  it.each([
    ['JSON corrompido', '{'],
    ['null', 'null'],
    ['string', '"token"'],
    ['sem refreshToken', JSON.stringify({ accessToken: 'a' })],
    ['sem accessToken', JSON.stringify({ refreshToken: 'r' })],
    ['tipos errados', JSON.stringify({ accessToken: 1, refreshToken: ['r'] })],
  ])('valor inválido no storage (%s) é tratado como sem sessão', (_, raw) => {
    window.localStorage.setItem(SESSION_KEY, raw)
    expect(readSession()).toBeNull()
  })
})

describe('decodeClaims', () => {
  it('lê as claims do payload', () => {
    const token = makeJwt({ sub: 'u1', role: 'manager', tenant_id: 't1', sid: 's1', exp: 1_800_000_000 })
    expect(decodeClaims(token)).toEqual({ sub: 'u1', role: 'manager', tenant_id: 't1', sid: 's1', exp: 1_800_000_000 })
  })

  it('admin da plataforma: tenant_id null', () => {
    expect(decodeClaims(makeJwt({ sub: 'u1', role: 'platform_admin', tenant_id: null, sid: 's', exp: 1 }))?.tenant_id).toBeNull()
  })

  it('claims opcionais ausentes ganham default (tenant null, sid vazio)', () => {
    expect(decodeClaims(makeJwt({ sub: 'u1', role: 'owner', exp: 5 }))).toEqual({ sub: 'u1', role: 'owner', tenant_id: null, sid: '', exp: 5 })
  })

  it('decodifica UTF-8 e base64url (com "-", "_" e sem padding)', () => {
    // "ação" e "?>" forçam bytes multibyte e os caracteres 62/63 do alfabeto base64.
    for (const sub of ['joão-ação', 'a', 'ab', 'abc', '??>>~~', 'ÿþý', '日本語', '🍕']) {
      const token = makeJwt({ sub, role: 'employee', tenant_id: 't', sid: 's', exp: 1 })
      expect(token.split('.')[1]).not.toMatch(/[+/=]/)
      expect(decodeClaims(token)?.sub).toBe(sub)
    }
  })

  it('ignora claims extras', () => {
    const claims = decodeClaims(makeJwt({ sub: 'u', role: 'hr', exp: 1, iat: 0, email: 'x@y.z' }))
    expect(claims).not.toHaveProperty('email')
  })

  it.each([
    ['vazio', ''],
    ['sem pontos', 'abc'],
    ['payload vazio', 'a..c'],
    ['payload que não é base64', 'a.@@@.c'],
    ['payload que não é JSON', `a.${btoa('nao-json')}.c`],
    ['payload JSON null', makeJwt(null)],
    ['payload lista', makeJwt([1, 2])],
    ['sem sub', makeJwt({ role: 'owner', exp: 1 })],
    ['sem role', makeJwt({ sub: 'u', exp: 1 })],
    ['sem exp', makeJwt({ sub: 'u', role: 'owner' })],
    ['exp em string', makeJwt({ sub: 'u', role: 'owner', exp: '1' })],
    ['sub numérico', makeJwt({ sub: 1, role: 'owner', exp: 1 })],
  ])('token malformado (%s) → null, sem lançar', (_, token) => {
    expect(decodeClaims(token)).toBeNull()
  })
})

describe('expiração', () => {
  const session: StoredSession = {
    accessToken: 'a',
    refreshToken: 'r',
    accessExpiresAt: '2026-11-10T12:15:00.000Z',
    refreshExpiresAt: '2026-11-24T12:00:00.000Z',
  }
  const at = (iso: string) => new Date(iso).getTime()

  it('msUntilExpiry: positivo antes, zero no instante, negativo depois', () => {
    expect(msUntilExpiry(session, at('2026-11-10T12:00:00.000Z'))).toBe(15 * 60_000)
    expect(msUntilExpiry(session, at('2026-11-10T12:15:00.000Z'))).toBe(0)
    expect(msUntilExpiry(session, at('2026-11-10T12:16:00.000Z'))).toBe(-60_000)
  })

  it('isRefreshExpired: expira exatamente no instante (≤)', () => {
    expect(isRefreshExpired(session, at('2026-11-24T11:59:59.999Z'))).toBe(false)
    expect(isRefreshExpired(session, at('2026-11-24T12:00:00.000Z'))).toBe(true)
    expect(isRefreshExpired(session, at('2026-12-01T00:00:00.000Z'))).toBe(true)
  })

  it('usa o relógio atual por default', () => {
    const future = { ...session, accessExpiresAt: new Date(Date.now() + 60_000).toISOString(), refreshExpiresAt: new Date(Date.now() + 60_000).toISOString() }
    expect(msUntilExpiry(future)).toBeGreaterThan(0)
    expect(isRefreshExpired(future)).toBe(false)
    expect(isRefreshExpired({ ...session, refreshExpiresAt: new Date(Date.now() - 1).toISOString() })).toBe(true)
  })
})
