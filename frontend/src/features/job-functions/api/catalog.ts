import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { SetJobFunctionUnitsRequest } from '@/shared/api/planned'
import { staffApi, staffKeys } from '@/entities/staff'

/**
 * Leitura e escritas do catálogo de funções. Toda escrita invalida `staffKeys.jobFunctions()`,
 * que é prefixo das chaves de habilitação por unidade — uma invalidação atualiza as duas listas.
 */

/** Habilitação por unidade (PREVISTA — Stage 3.11). No modo `live` falha com `not_available`. */
export function useJobFunctionEnablement(enabled: boolean) {
  return useQuery({
    queryKey: staffKeys.jobFunctionsWithUnits(),
    queryFn: staffApi.listJobFunctionsWithUnits,
    enabled,
  })
}

function useInvalidateCatalog() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: staffKeys.jobFunctions() })
}

/** Cria (sem `id`) ou renomeia (com `id`) uma função. */
export function useSaveJobFunction() {
  const invalidate = useInvalidateCatalog()
  return useMutation({
    mutationFn: ({ id, name }: { id: string | null; name: string }) =>
      id === null ? staffApi.createJobFunction(name) : staffApi.renameJobFunction(id, name),
    onSuccess: invalidate,
  })
}

export function useDeleteJobFunction() {
  const invalidate = useInvalidateCatalog()
  return useMutation({
    mutationFn: (id: string) => staffApi.deleteJobFunction(id),
    onSuccess: invalidate,
  })
}

export function useSetJobFunctionUnits() {
  const invalidate = useInvalidateCatalog()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: SetJobFunctionUnitsRequest }) => staffApi.setJobFunctionUnits(id, body),
    onSuccess: invalidate,
  })
}
