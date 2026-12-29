import { errorCode, isApiError } from '@/shared/api/errors'
import type { NotDeliveredReason } from '@/shared/api/schema'

export const REASONS: ReadonlyArray<[reason: NotDeliveredReason, label: string]> = [
  ['customer_absent', 'Cliente ausente'],
  ['address_not_found', 'Endereço não encontrado'],
  ['customer_refused', 'Cliente recusou'],
  ['cancelled', 'Pedido cancelado'],
  ['other', 'Outro motivo'],
]

export const reasonLabel = (reason: NotDeliveredReason | null) => REASONS.find(([value]) => value === reason)?.[1]

export const isLinkGone = (error: unknown) => errorCode(error) === 'courier_link_not_available'

/** Falha que passa sozinha: o que foi marcado continua guardado e vai de novo. */
export const isTransient = (error: unknown) =>
  !isApiError(error) || error.status === 0 || error.status === 429 || error.status >= 500 || errorCode(error) === 'delivery_version_conflict'

export function failureMessage(error: unknown): string {
  if (isApiError(error) && error.status === 0) return 'Sem sinal. Confira a internet do celular.'
  if (isApiError(error) && error.status === 429) return 'Foram muitos pedidos seguidos. Espere um minuto.'
  return 'O sistema do restaurante não respondeu.'
}

/** Por que o servidor não aceitou o que foi marcado; repetir daria no mesmo. */
export function refusalMessage(error: unknown): string {
  switch (errorCode(error)) {
    case 'stop_already_settled':
    case 'invalid_delivery_transition':
      return 'o restaurante já tinha marcado diferente. Vale o que está na lista.'
    case 'delivery_not_in_run':
      return 'não faz mais parte desta saída. Avise o restaurante do que aconteceu.'
    case 'invalid_run_status':
      return 'a saída ainda não foi liberada pelo restaurante. Marque de novo depois.'
    default:
      return 'o sistema não aceitou o que você marcou. Tente de novo ou avise o restaurante.'
  }
}
