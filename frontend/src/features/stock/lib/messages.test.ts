import { describe, expect, it } from 'vitest'
import { ApiError } from '@/shared/api/errors'
import { stockErrorMessage } from './messages'

const refused = (payload: object | null) =>
  stockErrorMessage(new ApiError({ status: 422, type: 'inventory_error', detail: 'o motivo do servidor', payload }))

describe('nota recusada', () => {
  // Os valores de `InvoiceRefusal` do backend.
  it.each([
    ['unsupported_layout', /formato que o sistema não lê/],
    ['consumer_receipt', /cupom fiscal de consumidor/],
    ['other_document', /não é de uma nota de compra/],
    ['test_environment', /é de teste/],
    ['canceled', /foi cancelada pelo fornecedor/],
    ['not_authorized', /SEFAZ não autorizou/],
    ['complement', /é complementar, não de compra/],
    ['adjustment', /é de ajuste, não de compra/],
    ['return', /é de devolução, não de compra/],
    ['other_purpose', /não é de compra/],
    ['inbound', /nota de entrada emitida por quem recebeu/],
  ])('%s: explica em português de quem compra', (reason, text) => {
    expect(refused({ code: 'invoice_not_accepted', reason })).toMatch(text)
  })

  it('motivo que a tela não conhece fica com a mensagem do servidor', () => {
    expect(refused({ code: 'invoice_not_accepted', reason: 'novo' })).toBe('O motivo do servidor')
    expect(refused({ code: 'invalid_invoice' })).toBe('O motivo do servidor')
    expect(refused(null)).toBe('O motivo do servidor')
  })
})
