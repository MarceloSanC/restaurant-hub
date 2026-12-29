import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo } from 'react'
import { apiFetch } from '@/shared/api/client'
import { ApiError, isApiError } from '@/shared/api/errors'
import type { ModuleId } from '@/shared/api/planned'
import type { ModuleSettings, UpdateModuleSettingsRequest } from '@/shared/api/schema'
import { MODULES } from './catalog'

/** Quais módulos estão ligados neste restaurante. */
export type ModulePreferences = Record<ModuleId, boolean>

const PATH = '/module-settings'
const keyOf = (tenantId: string | null) => ['module-settings', tenantId] as const

/** O módulo tem outro nome na API; os demais se chamam igual nos dois lados. */
const SERVER_NAME: Partial<Record<ModuleId, string>> = { 'table-orders': 'ordering' }
const serverName = (id: ModuleId) => SERVER_NAME[id] ?? id

const forEachModule = (on: (id: ModuleId) => boolean) =>
  Object.fromEntries(MODULES.map((m) => [m.id, !m.optional || on(m.id)])) as ModulePreferences
const EVERY_MODULE = forEachModule(() => true)
const ONLY_REQUIRED = forEachModule(() => false)

/** A escolha na tela não é mais a do servidor: outra pessoa gravou, ou o produto ganhou um módulo. */
export const isModulesChanged = (error: unknown) =>
  isApiError(error) && error.type === 'identity_error' && (error.status === 409 || error.status === 422)

/**
 * Quais módulos o restaurante usa (`GET`/`PUT /module-settings`, Stage 13.6 do backend, ADR 13.6.0001).
 * Vale para todo papel e todo aparelho; só o dono grava. Desligar tira o módulo do menu e das rotas da
 * SPA e **não** é controle de acesso: a API segue respondendo a quem tem a permissão.
 *
 * Enquanto não há resposta, só o obrigatório aparece: o módulo desligado não pisca no menu. Se a leitura
 * falhar, tudo aparece: uma preferência de menu que não deu para ler não tira a tela de quem trabalha.
 */
export function useModules(tenantId: string | null) {
  const queryClient = useQueryClient()
  const server = useQuery({
    queryKey: keyOf(tenantId),
    queryFn: () => apiFetch<ModuleSettings>(PATH),
    enabled: tenantId !== null,
    staleTime: 60_000,
    // O menu nunca desmonta: é voltando à aba que ele fica sabendo do que o dono mudou.
    refetchOnWindowFocus: true,
    refetchInterval: ({ state }) => (state.data === undefined && state.errorUpdateCount > 0 ? 10_000 : false),
  })
  const settings = server.data
  const failed = tenantId !== null && settings === undefined && server.errorUpdateCount > 0

  const preferences = useMemo<ModulePreferences>(() => {
    // Sem restaurante (admin da plataforma) não há escolha a aplicar.
    if (tenantId === null || failed) return EVERY_MODULE
    if (settings === undefined) return ONLY_REQUIRED
    return forEachModule((id) => settings.modules[serverName(id)] === true)
  }, [tenantId, failed, settings])

  /**
   * Liga ou desliga um módulo sobre a versão que está NA TELA. A gravação leva a escolha inteira, com
   * os módulos que esta SPA não conhece. Recusada porque mudou no servidor, relê antes de lançar: quem
   * chamou avisa e a tela já mostra como ficou.
   */
  const setEnabled = useCallback(
    async (id: ModuleId, enabled: boolean) => {
      const queryKey = keyOf(tenantId)
      const shown = queryClient.getQueryData<ModuleSettings>(queryKey)
      if (!shown) throw new Error('Os módulos ainda não foram lidos. Espere a lista carregar.')
      const body: UpdateModuleSettingsRequest = {
        modules: { ...shown.modules, [serverName(id)]: enabled },
        expected_version: shown.version,
      }
      try {
        const saved = await apiFetch<ModuleSettings>(PATH, { method: 'PUT', body })
        // Uma releitura em voo traria a escolha anterior de volta.
        await queryClient.cancelQueries({ queryKey })
        queryClient.setQueryData(queryKey, saved)
      } catch (error) {
        if (isModulesChanged(error)) await queryClient.refetchQueries({ queryKey })
        throw error
      }
    },
    [queryClient, tenantId],
  )

  return {
    preferences,
    setEnabled,
    /** Ainda não se sabe quais estão ligados. */
    loading: tenantId !== null && settings === undefined && !failed,
    /** Não deu para saber; a leitura é repetida sozinha. */
    failure: failed ? (server.error ?? new ApiError({ status: 0, type: 'network' })) : null,
    retry: () => void server.refetch(),
  }
}
