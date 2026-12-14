import { createContext, use } from 'react'
import type { Employee, JobFunctionResponse } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import type { ViolationLookups } from '@/entities/schedule'
import type { EmployeeTotal } from '../lib/schedule-view'
import type { ScheduleEditor } from './useScheduleEditor'

/** Diálogo aberto no editor — um por vez, controlado pela página. */
export type EditorDialog =
  | { kind: 'band'; day: IsoDate; bandId?: string }
  | { kind: 'demand'; bandId: string }
  | { kind: 'assign'; demandId: string }
  | { kind: 'assignment'; assignmentId: string }
  | { kind: 'autofill' }

export interface EditorContextValue {
  unitId: string
  editor: ScheduleEditor
  /** Corte do dia operacional (configuração atual do restaurante). */
  dayCutoff: string
  /** Cadastro da unidade, com desligados (para nomes); os seletores filtram os ativos. */
  employees: Employee[]
  functions: JobFunctionResponse[]
  lookups: ViolationLookups
  /** Alocações citadas por violações do estado resultante. */
  flagged: Map<string, 'block' | 'warn'>
  /** Horas por pessoa no estado resultante (minutos do servidor, somados). */
  totals: Map<string, EmployeeTotal>
  open: (dialog: EditorDialog) => void
  /** Copia para o dia os turnos do mesmo dia da semana anterior (lote pendente). */
  copyDay: (day: IsoDate) => void
  /** Dia cuja cópia está em andamento, se houver. */
  copyingDay: IsoDate | null
}

export const EditorContext = createContext<EditorContextValue | null>(null)

export function useEditor(): EditorContextValue {
  const value = use(EditorContext)
  if (!value) throw new Error('useEditor fora do ScheduleWorkspace')
  return value
}
