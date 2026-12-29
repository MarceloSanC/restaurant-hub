import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { ModuleSettings } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { apiFailure, connectStoredSessionAuth } from '@/test/helpers'
import { installMock, loginAs } from '@/test/render'

/** Módulos ligados contra o contrato da Stage 13.6 do backend. */
const read = () => apiFetch<ModuleSettings>('/module-settings')
const write = (body: unknown) => apiFetch<ModuleSettings>('/module-settings', { method: 'PUT', body })

beforeEach(connectStoredSessionAuth)
afterEach(() => {
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('GET e PUT /module-settings', () => {
  it('quem nunca gravou recebe o default na versão 0, com estoque, vendas e entregas ligados e pedidos em mesa desligado', async () => {
    installMock('empty')
    await loginAs('owner')
    await expect(read()).resolves.toEqual({
      modules: { scheduling: true, timeclock: true, inventory: true, pos: true, ordering: false, delivery: true, hub: true },
      version: 0,
    })
  })

  it('todo papel do restaurante lê e só o dono grava', async () => {
    installMock()
    for (const role of ['manager', 'hr', 'employee'] as const) {
      await loginAs(role)
      const { modules, version } = await read()
      expect(modules.inventory).toBe(true)
      expect(await apiFailure(write({ modules, expected_version: version }))).toMatchObject({ status: 403 })
    }
    await loginAs('admin')
    expect(await apiFailure(read())).toMatchObject({ status: 403 })
  })

  it('a escolha vai inteira, sob a versão lida', async () => {
    installMock()
    await loginAs('owner')
    const { modules, version } = await read()
    await expect(write({ modules: { ...modules, ordering: false }, expected_version: version })).resolves.toEqual({
      modules: { ...modules, ordering: false },
      version: version + 1,
    })
    expect(await apiFailure(write({ modules, expected_version: version }))).toMatchObject({
      status: 409,
      type: 'identity_error',
      payload: { expected_version: version, current_version: version + 1 },
    })
    const refused = async (over: object) => (await apiFailure(write({ modules: { ...modules, ...over }, expected_version: version + 1 }))).status
    expect(await refused({ scheduling: false })).toBe(422)
    expect(await refused({ cardapio: true })).toBe(422)
    const { ordering: _dropped, ...partial } = modules
    expect((await apiFailure(write({ modules: partial, expected_version: version + 1 }))).status).toBe(422)
  })
})
