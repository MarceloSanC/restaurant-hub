import { afterEach, describe, expect, it, vi } from 'vitest'
import { applyBranding, branding } from './branding'
import { demoAccounts, registerDemoAccounts } from './demo'

afterEach(() => {
  vi.unstubAllEnvs()
  vi.resetModules()
  document.documentElement.style.removeProperty('--accent')
  registerDemoAccounts([], '')
})

async function loadEnv(vars: Record<string, string | undefined>, dev?: boolean) {
  vi.resetModules()
  for (const [key, value] of Object.entries(vars)) vi.stubEnv(key, value)
  if (dev !== undefined) vi.stubEnv('DEV', dev)
  return (await import('./env')).env
}

describe('env', () => {
  it('sem VITE_USE_MOCK, em dev, o default é mock', async () => {
    const env = await loadEnv({ VITE_USE_MOCK: undefined }, true)
    expect(env.apiMode).toBe('mock')
  })

  it('sem VITE_USE_MOCK, em produção, o default é live', async () => {
    const env = await loadEnv({ VITE_USE_MOCK: '' }, false)
    expect(env.apiMode).toBe('live')
  })

  it.each([
    ['true', 'mock'],
    ['false', 'live'],
    ['TRUE', 'live'],
    ['1', 'live'],
  ])('VITE_USE_MOCK=%s → %s (só o literal "true" liga o mock)', async (raw, mode) => {
    const env = await loadEnv({ VITE_USE_MOCK: raw })
    expect(env.apiMode).toBe(mode)
  })

  it('apiBaseUrl tem default local e perde a barra final', async () => {
    expect((await loadEnv({ VITE_API_BASE_URL: undefined })).apiBaseUrl).toBe('http://localhost:8000')
    expect((await loadEnv({ VITE_API_BASE_URL: 'https://api.exemplo.com/' })).apiBaseUrl).toBe('https://api.exemplo.com')
  })

  it('sem a versão dos termos, o cadastro fica fechado no modo live e aberto na demo', async () => {
    const version = async (vars: Record<string, string>) => (await loadEnv(vars)).signupTermsVersion
    expect(await version({ VITE_USE_MOCK: 'false', VITE_SIGNUP_TERMS_VERSION: ' ' })).toBeNull()
    expect(await version({ VITE_USE_MOCK: 'false', VITE_SIGNUP_TERMS_VERSION: '2027-01' })).toBe('2027-01')
    expect(await version({ VITE_USE_MOCK: 'true', VITE_SIGNUP_TERMS_VERSION: '' })).toBe('rascunho')
  })

  it('repassa o cenário do mock cru (quem valida é a camada de mock)', async () => {
    expect((await loadEnv({ VITE_MOCK_SCENARIO: 'empty' })).mockScenario).toBe('empty')
  })
})

describe('branding', () => {
  it('tem fallback neutro', () => {
    expect(branding.appName).toBe('Restaurant Hub')
    expect(branding.tagline).toBe('Gestão de restaurantes')
    expect(branding.accentColor).toBeNull()
  })

  it('applyBranding define o título e, se houver, a cor de acento', () => {
    applyBranding({ appName: 'Cantina', tagline: 't', accentColor: null })
    expect(document.title).toBe('Cantina')
    expect(document.documentElement.style.getPropertyValue('--accent')).toBe('')
    applyBranding({ appName: 'Cantina', tagline: 't', accentColor: 'rgb(1, 2, 3)' })
    expect(document.documentElement.style.getPropertyValue('--accent')).toBe('rgb(1, 2, 3)')
  })

  it('lê as variáveis VITE_BRAND_*', async () => {
    vi.resetModules()
    vi.stubEnv('VITE_BRAND_NAME', 'Bella Vista')
    vi.stubEnv('VITE_BRAND_TAGLINE', 'Cantina')
    vi.stubEnv('VITE_BRAND_ACCENT', 'red')
    const fresh = (await import('./branding')).branding
    expect(fresh).toEqual({ appName: 'Bella Vista', tagline: 'Cantina', accentColor: 'red' })
  })
})

describe('contas de demonstração', () => {
  it('começa vazio e devolve o que o app registrou', () => {
    expect(demoAccounts()).toEqual({ accounts: [], password: '' })
    const list = [{ email: 'a@b.c', role: 'owner', label: 'Dono' }]
    registerDemoAccounts(list, 'demo1234')
    expect(demoAccounts()).toEqual({ accounts: list, password: 'demo1234' })
  })
})
