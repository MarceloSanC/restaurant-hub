import { useQuery } from '@tanstack/react-query'
import { apiFetch } from '@/shared/api/client'
import type { Subscription } from '@/shared/api/schema'
import { useSession } from '@/entities/session'

export const subscriptionKeys = {
  all: ['subscription'] as const,
  own: (tenantId: string | null) => ['subscription', tenantId] as const,
}

/**
 * A assinatura do restaurante em foco (`GET /subscription`, Stage 13.2 do backend). Só o dono a lê, o
 * admin agindo como dono inclusive; aos demais papéis a consulta nem sai (`data` fica `undefined`).
 */
export function useSubscription() {
  const { can, tenantId } = useSession()
  return useQuery({
    queryKey: subscriptionKeys.own(tenantId),
    queryFn: () => apiFetch<Subscription>('/subscription'),
    enabled: tenantId !== null && can('manage_tenant'),
    staleTime: 60_000,
    // Quem paga o faz em outra aba: voltando a esta, a situação nova aparece.
    refetchOnWindowFocus: true,
  })
}
