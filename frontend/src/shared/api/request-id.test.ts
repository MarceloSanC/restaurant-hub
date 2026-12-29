import { describe, expect, it } from 'vitest'
import { ApiError } from './errors'
import { createResend } from './request-id'

const failure = (status: number, code?: string) => new ApiError({ status, type: 'inventory_error', payload: { code } })

/** Envia e devolve a chave usada; com `error`, o envio falha. */
async function keyOf(resend: ReturnType<typeof createResend>, content: unknown, error?: ApiError): Promise<string> {
  let used = ''
  const sending = resend(content, async (id) => {
    used = id
    if (error) throw error
  })
  if (error) await expect(sending).rejects.toBe(error)
  else await sending
  return used
}

describe('createResend', () => {
  it('depois de uma falha, o mesmo conteúdo repete a chave, mesmo tendo passado por outro', async () => {
    const resend = createResend()
    const first = await keyOf(resend, { quantity: '5' }, failure(500))
    expect(first).toMatch(/^[0-9a-f-]{36}$/)
    const other = await keyOf(resend, { quantity: '7' }, failure(422, 'invalid_quantity'))
    expect(other).not.toBe(first)
    expect(await keyOf(resend, { quantity: '5' }, failure(500))).toBe(first)
    expect(await keyOf(resend, { quantity: '7' })).toBe(other)
  })

  it.each([
    'entry_request_reused',
    'order_request_reused',
    'delivery_request_reused',
    'courier_request_reused',
  ])('gravado, ou recusada a chave (%s), o mesmo conteúdo é um envio novo', async (code) => {
    const resend = createResend()
    const saved = await keyOf(resend, 'a')
    const next = await keyOf(resend, 'a', failure(409, code))
    expect(next).not.toBe(saved)
    expect(await keyOf(resend, 'a')).not.toBe(next)
  })
})
