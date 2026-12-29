import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'
import { inventoryApi, stockKeys } from './api'

/** Ordem de dicionário em português; o servidor ordena por byte ("Água" viria depois de "Zimbro"). */
const byName = new Intl.Collator('pt-BR', { numeric: true })

export function useStock(unitId: string, enabled: boolean) {
  return useQuery({
    queryKey: stockKeys.list(unitId),
    queryFn: () => inventoryApi.listStock(unitId),
    enabled: enabled && unitId !== '',
    select: (items) => [...items].sort((a, b) => byName.compare(a.name, b.name)),
  })
}

/** Relê saldos, históricos e notas. O insumo é do restaurante, então vale para todas as unidades. */
export function useRefreshStock() {
  const queryClient = useQueryClient()
  return useCallback(() => void queryClient.invalidateQueries({ queryKey: stockKeys.all }), [queryClient])
}
