import { describe, expect, it } from 'vitest'
import { ApiError, errorCode, errorMessage, isApiError, messageFor, READ_ONLY_MESSAGE } from './errors'

describe('messageFor', () => {
  it('not_available com Stage', () => {
    expect(messageFor({ status: 501, type: 'not_available', planned: { stage: '4.5', title: 'A montagem da escala' } })).toBe(
      'A API ainda não oferece a montagem da escala — depende de Stage 4.5 do backend.',
    )
  })

  it('not_available de lacuna (sem Stage) e sem referência', () => {
    expect(messageFor({ status: 501, type: 'not_available', planned: { stage: null, title: 'O perfil' } })).toBe(
      'A API ainda não oferece o perfil — depende de um endpoint ainda não planejado no backend.',
    )
    expect(messageFor({ status: 501, type: 'not_available' })).toMatch(/^A API ainda não oferece este recurso/)
  })

  it('rede: pelo tipo ou pelo status 0', () => {
    const text = 'Não foi possível conectar à API. Verifique sua conexão ou se o servidor está no ar.'
    expect(messageFor({ status: 0, type: 'network' })).toBe(text)
    expect(messageFor({ status: 0, type: 'unknown' })).toBe(text)
  })

  it('401/403/429 ignoram o detail constante do servidor', () => {
    expect(messageFor({ status: 401, type: 'unauthorized', detail: 'não autenticado' })).toBe('Sua sessão expirou. Entre novamente.')
    expect(messageFor({ status: 403, type: 'forbidden', detail: 'acesso negado' })).toBe('Você não tem permissão para esta ação.')
    expect(messageFor({ status: 429, type: 'unknown', detail: 'slow down' })).toMatch(/muitas tentativas/i)
  })

  it('422 de schema é genérico; 422 de domínio mostra o detail', () => {
    expect(messageFor({ status: 422, type: 'validation_error', detail: 'requisição inválida' })).toBe(
      'Os dados enviados estão em formato inválido. Revise o formulário.',
    )
    expect(messageFor({ status: 422, type: 'identity_error', detail: "papel inválido: 'x'" })).toBe("Papel inválido: 'x'")
  })

  it('5xx: internal_error avisa da gravação parcial; os demais são genéricos', () => {
    expect(messageFor({ status: 500, type: 'internal_error', detail: 'erro interno' })).toMatch(/pode já ter sido gravada/)
    expect(messageFor({ status: 502, type: 'unknown' })).toBe('Erro interno no servidor. Tente novamente em instantes.')
    expect(messageFor({ status: 500, type: 'unknown', detail: 'stack trace' })).not.toContain('stack trace')
  })

  it('sem detail cai no status', () => {
    expect(messageFor({ status: 404, type: 'unknown' })).toBe('Erro inesperado (HTTP 404).')
    expect(messageFor({ status: 409, type: 'staff_error', detail: '' })).toBe('Erro inesperado (HTTP 409).')
  })

  it('capitaliza só a primeira letra (inclusive acentuada)', () => {
    expect(messageFor({ status: 409, type: 'identity_error', detail: 'é preciso recarregar' })).toBe('É preciso recarregar')
  })
})

describe('ApiError', () => {
  it('é um Error com nome, campos e mensagem derivada', () => {
    const payload = { detail: 'x', type: 'staff_error', extra: 1 }
    const error = new ApiError({ status: 409, type: 'staff_error', detail: 'x', payload })
    expect(error).toBeInstanceOf(Error)
    expect(error.name).toBe('ApiError')
    expect(error.message).toBe('X')
    expect(error.payload).toBe(payload)
    expect(error.planned).toBeUndefined()
  })

  it.each([
    [401, 'isUnauthorized'],
    [403, 'isForbidden'],
    [404, 'isNotFound'],
    [409, 'isConflict'],
  ] as const)('status %i liga só %s', (status, flag) => {
    const error = new ApiError({ status, type: 'unknown' })
    const flags = ['isUnauthorized', 'isForbidden', 'isNotFound', 'isConflict', 'isNotAvailable'] as const
    for (const f of flags) expect(error[f]).toBe(f === flag)
  })

  it('isNotAvailable vem do tipo, não do status', () => {
    expect(new ApiError({ status: 501, type: 'not_available' }).isNotAvailable).toBe(true)
    expect(new ApiError({ status: 501, type: 'unknown' }).isNotAvailable).toBe(false)
  })
})

describe('isApiError / errorMessage', () => {
  it('reconhece só instâncias de ApiError', () => {
    expect(isApiError(new ApiError({ status: 0, type: 'network' }))).toBe(true)
    expect(isApiError(new Error('x'))).toBe(false)
    expect(isApiError({ status: 401, type: 'unauthorized' })).toBe(false)
    expect(isApiError(null)).toBe(false)
  })

  it('errorMessage usa a mensagem de qualquer Error e um genérico para o resto', () => {
    expect(errorMessage(new ApiError({ status: 403, type: 'forbidden' }))).toBe('Você não tem permissão para esta ação.')
    expect(errorMessage(new Error('falhou'))).toBe('falhou')
    expect(errorMessage('texto')).toBe('Erro inesperado.')
    expect(errorMessage(undefined)).toBe('Erro inesperado.')
  })
})

describe('errorCode', () => {
  it('lê o `code` da recusa e tolera corpo sem ele', () => {
    const refusal = (payload: unknown) => new ApiError({ status: 409, type: 'inventory_error', payload })
    expect(errorCode(refusal({ detail: 'x', type: 'inventory_error', code: 'ingredient_in_use' }))).toBe('ingredient_in_use')
    expect(errorCode(refusal({ detail: 'x' }))).toBeNull()
    expect(errorCode(refusal({ code: 7 }))).toBeNull()
    expect(errorCode(refusal(null))).toBeNull()
    expect(errorCode(new Error('x'))).toBeNull()
  })
})

describe('restaurante que só consulta (403 `subscription_read_only`)', () => {
  const refusal = (code?: string) =>
    new ApiError({ status: 403, type: 'billing_error', detail: 'a assinatura do restaurante não está em dia', payload: { type: 'billing_error', code } })

  it('tem mensagem própria, com o caminho do dono, e não se passa por falta de permissão', () => {
    const error = refusal('subscription_read_only')
    expect(error.message).toBe(READ_ONLY_MESSAGE)
    expect(error.message).toContain('Configurações › Assinatura')
    expect(error.isReadOnly).toBe(true)
    expect(error.isForbidden).toBe(false)
  })

  it('outro 403 continua sendo falta de permissão', () => {
    for (const error of [refusal('outra_coisa'), refusal(), new ApiError({ status: 403, type: 'forbidden' })]) {
      expect(error.message).toBe('Você não tem permissão para esta ação.')
      expect(error.isReadOnly).toBe(false)
      expect(error.isForbidden).toBe(true)
    }
  })
})
