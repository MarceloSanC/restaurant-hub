import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { isApiError } from '@/shared/api/errors'
import type { CreateLoginRequest, Employee, JobFunctionResponse } from '@/shared/api/schema'
import { compareBytes } from '@/shared/lib/utils'
import { staffApi, staffKeys, useJobFunctions } from '@/entities/staff'

// ── cache da equipe ─────────────────────────────────────────────────────────
/**
 * Toda escrita de funcionário devolve o registro COMPLETO (A.4) e não existe GET por id:
 * a resposta entra direto nas listagens em cache da unidade (ativos e com desligados),
 * e a invalidação em seguida confirma com o servidor.
 */
export function syncEmployee(queryClient: QueryClient, employee: Employee): void {
  const prefix = staffKeys.employees(employee.unit_id)
  for (const [queryKey, list] of queryClient.getQueriesData<Employee[]>({ queryKey: prefix })) {
    if (!list) continue
    const filter = queryKey[3] as { includeInactive?: boolean } | undefined
    const others = list.filter((item) => item.id !== employee.id)
    const listed = filter?.includeInactive === true || employee.active
    queryClient.setQueryData<Employee[]>(
      queryKey,
      // Mesma ordem do servidor: nome em ordem de bytes, depois id (A.8).
      listed ? [...others, employee].sort((a, b) => compareBytes(a.name, b.name) || compareBytes(a.id, b.id)) : others,
    )
  }
  void queryClient.invalidateQueries({ queryKey: prefix })
}

export function dropEmployee(queryClient: QueryClient, unitId: string, employeeId: string): void {
  const prefix = staffKeys.employees(unitId)
  queryClient.setQueriesData<Employee[]>({ queryKey: prefix }, (list) => list?.filter((item) => item.id !== employeeId))
  void queryClient.invalidateQueries({ queryKey: prefix })
}

// ── mutações ────────────────────────────────────────────────────────────────
/** Mutação que devolve o funcionário atualizado e já sincroniza o cache da unidade dele. */
export function useEmployeeWrite<TVariables = void>(write: (variables: TVariables) => Promise<Employee>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: write,
    onSuccess: (employee) => syncEmployee(queryClient, employee),
  })
}

export function useDeleteEmployee(unitId: string, employeeId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => staffApi.deleteEmployee(unitId, employeeId),
    onSuccess: () => dropEmployee(queryClient, unitId, employeeId),
  })
}

/**
 * Cria o login do funcionário. Sucesso: `setup_link` vem UMA vez, só no canal `link`.
 * Falha: a equipe é recarregada de qualquer forma — no 500 de envio de e-mail a conta e
 * o vínculo já existem, e a tela precisa mostrar isso.
 */
export function useCreateLogin(unitId: string, employeeId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (body: CreateLoginRequest) => {
      const result = await staffApi.createLogin(unitId, employeeId, body)
      // `EmployeeLoginResponse.employee` é o tipo gerado (perfil e períodos como string);
      // `Employee` é o mesmo dado com os campos estreitados em `schema.ts`.
      return { employee: result.employee as Employee, setupLink: result.setup_link }
    },
    onSuccess: ({ employee }) => syncEmployee(queryClient, employee),
    onError: () => queryClient.invalidateQueries({ queryKey: staffKeys.employees(unitId) }),
  })
}

// ── funções atribuíveis ─────────────────────────────────────────────────────
export interface AssignableJobFunctions {
  isPending: boolean
  error: unknown
  /** Funções que podem ser atribuídas a um funcionário DESTA unidade. */
  assignable: JobFunctionResponse[]
  /** Catálogo inteiro do restaurante (para nomear funções já atribuídas). */
  catalog: JobFunctionResponse[]
  /** `true` quando a lista veio da habilitação por unidade (Stage 3.11). */
  scopedToUnit: boolean
  refetch: () => void
}

/**
 * Funções que o formulário de funcionário oferece. Com a Stage 3.11 (PREVISTA), só as
 * habilitadas na unidade (`GET /units/{u}/job-functions`); enquanto o backend não a
 * expõe (modo `live` → `not_available`), o catálogo inteiro do restaurante.
 */
export function useAssignableJobFunctions(unitId: string): AssignableJobFunctions {
  const catalog = useJobFunctions()
  const enabledHere = useQuery({
    queryKey: staffKeys.unitJobFunctions(unitId),
    queryFn: () => staffApi.listUnitJobFunctions(unitId),
    enabled: Boolean(unitId) && catalog.isSuccess,
  })
  const notAvailable = isApiError(enabledHere.error) && enabledHere.error.isNotAvailable
  const scopedToUnit = enabledHere.isSuccess
  const refetch = () => {
    void catalog.refetch()
    void enabledHere.refetch()
  }

  if (catalog.isError) {
    return { isPending: false, error: catalog.error, assignable: [], catalog: [], scopedToUnit, refetch }
  }
  if (enabledHere.isError && !notAvailable) {
    return { isPending: false, error: enabledHere.error, assignable: [], catalog: catalog.data ?? [], scopedToUnit, refetch }
  }
  if (catalog.isPending || enabledHere.isPending) {
    return { isPending: true, error: null, assignable: [], catalog: [], scopedToUnit, refetch }
  }
  return {
    isPending: false,
    error: null,
    assignable: scopedToUnit ? enabledHere.data : catalog.data,
    catalog: catalog.data,
    scopedToUnit,
    refetch,
  }
}
