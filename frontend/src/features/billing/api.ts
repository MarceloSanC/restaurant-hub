import { apiFetch } from '@/shared/api/client'
import type { Charge, IssueChargeRequest, RecordPaymentRequest, Subscription } from '@/shared/api/schema'

const enc = encodeURIComponent

/** Assinatura (Stages 13.2 e 13.3 do backend). A leitura do próprio restaurante é de `entities/subscription`. */
export const billingApi = {
  /**
   * A cobrança do próximo período, com `manage_tenant`. Repetir o pedido igual devolve a mesma cobrança;
   * paga e ainda sem aviso do provedor, é aqui que ela entra. Pode demorar mais de um minuto.
   */
  issueCharge: (body: IssueChargeRequest) => apiFetch<Charge>('/subscription/charges', { method: 'POST', body }),

  /** Todos os restaurantes, por nome (`manage_platform`). */
  list: () => apiFetch<Subscription[]>('/platform/subscriptions'),

  /** Marca o pagamento recebido por fora. Repetir com os mesmos dados não estende de novo. */
  recordPayment: (tenantId: string, periodStartsOn: string, body: RecordPaymentRequest) =>
    apiFetch<Subscription>(`/platform/subscriptions/${enc(tenantId)}/payments/${enc(periodStartsOn)}`, { method: 'PUT', body }),
}

export const billingKeys = {
  platform: ['platform', 'subscriptions'] as const,
}
