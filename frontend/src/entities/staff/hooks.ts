import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import type { Employee, JobFunctionResponse } from '@/shared/api/schema'
import { staffApi, staffKeys } from './api'

/** Catálogo inteiro de funções do restaurante. */
export function useJobFunctions(enabled = true) {
  return useQuery({ queryKey: staffKeys.jobFunctions(), queryFn: staffApi.listJobFunctions, enabled })
}

/** Mapa id → nome para exibir funções a partir de `job_function_ids`. */
export function useJobFunctionNames(): Map<string, string> {
  const { data } = useJobFunctions()
  return useMemo(() => new Map((data ?? []).map((f: JobFunctionResponse) => [f.id, f.name])), [data])
}

/** Equipe de uma unidade (ativos por default). */
export function useEmployees(unitId: string | null | undefined, includeInactive = false) {
  return useQuery({
    queryKey: staffKeys.employeeList(unitId ?? '', includeInactive),
    queryFn: () => staffApi.listEmployees(unitId as string, includeInactive),
    enabled: Boolean(unitId),
  })
}

/** Um funcionário da unidade — não há GET por id; lê da listagem com desligados. */
export function useEmployee(unitId: string | undefined, employeeId: string | undefined) {
  const query = useEmployees(unitId, true)
  const employee: Employee | undefined = query.data?.find((e) => e.id === employeeId)
  return { ...query, employee }
}
