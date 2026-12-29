import { errorCode, errorMessage, isApiError } from '@/shared/api/errors'

/** Por que a cobrança não saiu, para o dono. */
export function chargeErrorMessage(error: unknown): string {
  switch (errorCode(error)) {
    case 'online_payment_not_configured':
      return 'O pagamento por aqui ainda não está ligado neste servidor. Combine o pagamento com quem administra o Restaurant Hub: ele é registrado na sua assinatura.'
    case 'monthly_amount_not_defined':
      return 'Sua assinatura ainda não tem valor a cobrar. Não há nada a pagar agora.'
    case 'payment_provider_unavailable':
      return 'O provedor de pagamento não respondeu. Tente de novo em instantes: você não será cobrado duas vezes.'
    default:
      return isApiError(error) && error.type === 'network'
        ? `${errorMessage(error)} Pode tentar de novo: você não será cobrado duas vezes.`
        : errorMessage(error)
  }
}

/** O período que o servidor espera, quando o pedido nomeou outro. */
export function expectedPeriod(error: unknown): string | null {
  if (errorCode(error) !== 'not_the_next_period' || !isApiError(error)) return null
  const { expected_period_starts_on: expected } = error.payload as { expected_period_starts_on?: unknown }
  return typeof expected === 'string' ? expected : null
}

/** Por que o pagamento não foi marcado, para o admin. */
export function paymentErrorMessage(error: unknown): string {
  if (errorCode(error) === 'period_already_paid') {
    return 'Este período já está pago, com outro valor ou outra data. Feche e confira a assinatura na lista.'
  }
  return isApiError(error) && error.type === 'network'
    ? `${errorMessage(error)} Pode tentar de novo com os mesmos dados: o período não é pago duas vezes.`
    : errorMessage(error)
}
