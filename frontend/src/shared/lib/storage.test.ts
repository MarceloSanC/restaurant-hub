import { afterEach, describe, expect, it, vi } from 'vitest'
import { readJson, removeKey, STORAGE_PREFIX, writeJson } from './storage'

afterEach(() => {
  vi.restoreAllMocks()
})

describe('storage — caminho feliz', () => {
  it('grava e lê JSON', () => {
    writeJson('rh:teste', { a: 1, lista: ['x'] })
    expect(window.localStorage.getItem('rh:teste')).toBe('{"a":1,"lista":["x"]}')
    expect(readJson('rh:teste', null)).toEqual({ a: 1, lista: ['x'] })
  })

  it('chave ausente devolve o fallback', () => {
    expect(readJson('rh:nao-existe', 'padrao')).toBe('padrao')
    const fallback = { tema: 'system' }
    expect(readJson('rh:nao-existe', fallback)).toBe(fallback)
  })

  it('valores "falsy" gravados não são confundidos com ausência', () => {
    writeJson('rh:zero', 0)
    writeJson('rh:falso', false)
    writeJson('rh:nulo', null)
    writeJson('rh:vazio', '')
    expect(readJson('rh:zero', 9)).toBe(0)
    expect(readJson('rh:falso', true)).toBe(false)
    expect(readJson('rh:nulo', 'x')).toBeNull()
    expect(readJson('rh:vazio', 'x')).toBe('')
  })

  it('removeKey apaga só a chave pedida', () => {
    writeJson('rh:a', 1)
    writeJson('rh:b', 2)
    removeKey('rh:a')
    expect(readJson('rh:a', null)).toBeNull()
    expect(readJson('rh:b', null)).toBe(2)
  })

  it('a área pedida é a única tocada', () => {
    writeJson('rh:area', 1, 'sessionStorage')
    expect(readJson('rh:area', null)).toBeNull()
    expect(readJson('rh:area', null, 'sessionStorage')).toBe(1)
    removeKey('rh:area')
    expect(readJson('rh:area', null, 'sessionStorage')).toBe(1)
    removeKey('rh:area', 'sessionStorage')
    expect(readJson('rh:area', null, 'sessionStorage')).toBeNull()
  })

  it('o prefixo das chaves do app é "rh:"', () => {
    expect(STORAGE_PREFIX).toBe('rh:')
  })
})

describe('storage — indisponível ou corrompido', () => {
  it('JSON corrompido cai no fallback', () => {
    window.localStorage.setItem('rh:ruim', '{nao-e-json')
    expect(readJson('rh:ruim', 'padrao')).toBe('padrao')
  })

  it('leitura que lança (modo privado, storage bloqueado) cai no fallback', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new DOMException('negado', 'SecurityError')
    })
    expect(readJson('rh:x', 'padrao')).toBe('padrao')
  })

  it('escrita que lança (cota estourada) é descartada sem derrubar', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('cheio', 'QuotaExceededError')
    })
    expect(() => writeJson('rh:x', { a: 1 })).not.toThrow()
  })

  it('valor não serializável (referência circular) é descartado sem derrubar', () => {
    const circular: Record<string, unknown> = {}
    circular.self = circular
    expect(() => writeJson('rh:x', circular)).not.toThrow()
    expect(readJson('rh:x', 'padrao')).toBe('padrao')
  })

  it('remoção que lança é ignorada', () => {
    vi.spyOn(Storage.prototype, 'removeItem').mockImplementation(() => {
      throw new DOMException('negado', 'SecurityError')
    })
    expect(() => removeKey('rh:x')).not.toThrow()
  })
})
