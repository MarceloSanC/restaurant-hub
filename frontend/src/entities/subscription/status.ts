import type { Subscription, SubscriptionStatus } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import { formatDate } from '@/shared/lib/format'

export const STATUS_LABELS: Record<SubscriptionStatus, string> = {
  trial: 'Em teste',
  active: 'Em dia',
  overdue: 'Em atraso',
  suspended: 'Suspensa',
  cancelled: 'Cancelada',
}

/** O último dia pago ou em teste; `null` é teste sem prazo. */
export function lastCoveredDay({ paid_through, trial_ends_on }: Subscription): IsoDate | null {
  if (paid_through === null || trial_ends_on === null) return paid_through ?? trial_ends_on
  return paid_through > trial_ends_on ? paid_through : trial_ends_on
}

export interface SubscriptionNotice {
  tone: 'warning' | 'negative'
  title: string
  text: string
}

/**
 * O que o dono precisa saber sem abrir a tela, ou `null` com a assinatura em ordem. Só fala em "só
 * consultar" quando o servidor diz que isso vale (`read_only`, `read_only_from`): o bloqueio pode estar
 * desligado nele (ADR 13.4.0001 do backend).
 */
export function subscriptionNotice(subscription: Subscription): SubscriptionNotice | null {
  const { status, read_only: readOnly, read_only_from: readOnlyFrom } = subscription
  const title = status === 'overdue' ? 'Assinatura em atraso' : status === 'suspended' ? 'Assinatura suspensa' : 'Assinatura cancelada'
  if (readOnly) {
    return {
      tone: 'negative',
      title: `${title}: o restaurante só pode consultar`,
      text: 'Ninguém da equipe consegue gravar nada. Os dados continuam guardados, e tudo volta assim que o pagamento for confirmado.',
    }
  }
  if (readOnlyFrom !== null) {
    return {
      tone: 'warning',
      title,
      text: `Sem pagamento, a partir de ${formatDate(readOnlyFrom)} o restaurante só vai poder consultar: ninguém da equipe grava nada.`,
    }
  }
  if (status === 'overdue') return { tone: 'warning', title, text: `O último período terminou em ${formatDate(lastCoveredDay(subscription))}.` }
  if (status === 'suspended') return { tone: 'warning', title, text: `Não há pagamento desde ${formatDate(lastCoveredDay(subscription))}.` }
  if (status === 'cancelled') return { tone: 'warning', title, text: `Desde ${formatDate(subscription.cancelled_on)}. Um pagamento a reativa.` }
  return null
}
