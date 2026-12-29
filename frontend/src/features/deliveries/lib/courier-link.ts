/**
 * Endereço que o entregador abre: `{origem da SPA}/entrega#{código}`. O código vai no fragmento porque
 * ele é a credencial da saída, e o fragmento não chega a servidor nem a log de acesso (ADR 12.4.0001 do
 * backend). Quem abre a página é a Stage 12.2.
 */
export const courierLinkUrl = (token: string, origin: string = window.location.origin) => `${origin}/entrega#${token}`

/** O número que o WhatsApp entende, com o país; `null` se o telefone não tem DDD. */
export function whatsappNumber(phone: string): string | null {
  const digits = phone.replace(/\D/g, '')
  if (phone.trim().startsWith('+')) return digits
  const local = digits.replace(/^0+/, '')
  if (local.length === 10 || local.length === 11) return `55${local}`
  return local.startsWith('55') && (local.length === 12 || local.length === 13) ? local : null
}

/** Abre a conversa com a mensagem pronta; sem número, o WhatsApp pergunta a quem mandar. */
export const whatsappUrl = (phone: string, text: string) => `https://wa.me/${whatsappNumber(phone) ?? ''}?text=${encodeURIComponent(text)}`
