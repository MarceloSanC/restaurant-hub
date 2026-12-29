import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo } from 'react'
import { apiFetch } from '@/shared/api/client'
import { ApiError } from '@/shared/api/errors'
import type { ModuleId } from '@/shared/api/planned'
import type { ModuleSettings, UpdateModuleSettingsRequest } from '@/shared/api/schema'
import { useModulePreferences, type ModulePreferences } from './preferences'

const PATH = '/module-settings'
const keyOf = (tenantId: string | null) => ['module-settings', tenantId] as const

/**
 * Quais módulos o restaurante usa. "Pedidos em mesa" vem do servidor (`GET /module-settings`, Stage
 * 13.6 do backend): ligá-lo abre as rotas sem login do QR code, então o que a tela mostra tem de ser o
 * que vale lá, e ele nasce desligado. Os outros seguem na preferência deste navegador até a Stage 13.3,
 * que troca só este arquivo.
 */
export function useModules(tenantId: string | null) {
  const queryClient = useQueryClient()
  const { preferences: local, setEnabled: setLocal } = useModulePreferences(tenantId)
  const server = useQuery({
    queryKey: keyOf(tenantId),
    queryFn: () => apiFetch<ModuleSettings>(PATH),
    enabled: tenantId !== null,
    // A tela fixa da cozinha pode ligar antes da rede: sem resposta ainda, insiste sozinha.
    refetchInterval: ({ state }) => (state.data === undefined && state.errorUpdateCount > 0 ? 10_000 : false),
  })
  // Sem restaurante (admin da plataforma) tudo fica visível, como na preferência local.
  const ordering = tenantId === null || server.data?.modules.ordering === true
  const preferences = useMemo<ModulePreferences>(() => ({ ...local, 'table-orders': ordering }), [local, ordering])

  const setEnabled = useCallback(
    async (id: ModuleId, enabled: boolean) => {
      if (id !== 'table-orders') return setLocal(id, enabled)
      // A gravação leva a escolha inteira: relida agora, não desfaz a que outro dono acabou de fazer.
      const { modules, version } = await apiFetch<ModuleSettings>(PATH)
      const body: UpdateModuleSettingsRequest = { modules: { ...modules, ordering: enabled }, expected_version: version }
      queryClient.setQueryData(keyOf(tenantId), await apiFetch<ModuleSettings>(PATH, { method: 'PUT', body }))
    },
    [queryClient, setLocal, tenantId],
  )

  const unanswered = tenantId !== null && server.data === undefined
  return {
    preferences,
    setEnabled,
    /** Ainda não se sabe se "Pedidos em mesa" está ligado. */
    loading: unanswered && server.errorUpdateCount === 0,
    /** Não deu para saber; a leitura é repetida sozinha. */
    failure: unanswered && server.errorUpdateCount > 0 ? (server.error ?? new ApiError({ status: 0, type: 'network' })) : null,
    retry: () => void server.refetch(),
  }
}
