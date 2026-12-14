import { useMutation, useQueryClient } from '@tanstack/react-query'
import type { SetJobFunctionUnitsRequest } from '@/shared/api/schema'
import { staffApi, staffKeys } from '@/entities/staff'

/**
 * Escritas do catálogo de funções. Toda escrita invalida `staffKeys.jobFunctions()`, que é
 * prefixo das chaves por unidade — uma invalidação atualiza o catálogo e as listas das unidades.
 */

function useInvalidateCatalog() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: staffKeys.jobFunctions() })
}

/** Cria uma função habilitada em `unitIds` (`null` = todas as unidades — só o dono). */
export function useCreateJobFunction() {
  const invalidate = useInvalidateCatalog()
  return useMutation({
    mutationFn: ({ name, unitIds }: { name: string; unitIds: string[] | null }) => staffApi.createJobFunction(name, unitIds),
    onSuccess: invalidate,
  })
}

export function useRenameJobFunction() {
  const invalidate = useInvalidateCatalog()
  return useMutation({
    mutationFn: ({ id, name }: { id: string; name: string }) => staffApi.renameJobFunction(id, name),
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
