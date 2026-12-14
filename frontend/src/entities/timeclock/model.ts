import { CircleCheck, ClockAlert, ClockPlus, Hourglass, LogOut, UserX, type LucideIcon } from 'lucide-react'
import type { AttendanceStatus } from '@/shared/api/planned'

/**
 * Vocabulário do previsto × realizado (Step 7), compartilhado pelo relatório de ponto e
 * pelo hub. Os literais são INFERRED (a Stage 7.2 os define); os rótulos seguem o roadmap:
 * cumprido, atraso, falta, extra fora da escala.
 */
export interface AttendanceStatusInfo {
  /** Rótulo de uma ocorrência ("Atraso"). */
  label: string
  /** Rótulo da contagem ("Atrasos"). */
  plural: string
  description: string
  tone: 'positive' | 'warning' | 'negative' | 'info' | 'neutral'
  icon: LucideIcon
}

/** Ordem de leitura: do que deu certo ao que ainda não aconteceu. */
export const ATTENDANCE_STATUSES: readonly AttendanceStatus[] = [
  'on_time',
  'late',
  'early_leave',
  'absent',
  'unscheduled',
  'pending',
]

export const ATTENDANCE_STATUS_INFO: Record<AttendanceStatus, AttendanceStatusInfo> = {
  on_time: {
    label: 'Pontual',
    plural: 'Pontuais',
    description: 'Entrada e saída dentro das tolerâncias.',
    tone: 'positive',
    icon: CircleCheck,
  },
  late: {
    label: 'Atraso',
    plural: 'Atrasos',
    description: 'Entrada depois do início do turno, além da tolerância.',
    tone: 'warning',
    icon: ClockAlert,
  },
  early_leave: {
    label: 'Saída antecipada',
    plural: 'Saídas antecipadas',
    description: 'Saída antes do fim do turno, além da tolerância.',
    tone: 'warning',
    icon: LogOut,
  },
  absent: {
    label: 'Falta',
    plural: 'Faltas',
    description: 'Turno encerrado sem nenhuma marcação.',
    tone: 'negative',
    icon: UserX,
  },
  unscheduled: {
    label: 'Fora da escala',
    plural: 'Extras fora da escala',
    description: 'Marcação de quem não estava escalado no dia.',
    tone: 'info',
    icon: ClockPlus,
  },
  pending: {
    label: 'Pendente',
    plural: 'Pendentes',
    description: 'Turno futuro, em andamento ou ainda não importado do relógio.',
    tone: 'neutral',
    icon: Hourglass,
  },
}

/** Contagem por status com todos os status presentes (zero quando não há linha). */
export function emptyAttendanceCounts(): Record<AttendanceStatus, number> {
  return { on_time: 0, late: 0, early_leave: 0, absent: 0, unscheduled: 0, pending: 0 }
}

/**
 * Pontualidade = turnos cumpridos no horário ÷ turnos escalados já apurados. Pendentes e
 * marcações fora da escala não entram: não há previsto com que comparar.
 */
export function punctualityOf(counts: Record<AttendanceStatus, number>): number | null {
  const settled = counts.on_time + counts.late + counts.early_leave + counts.absent
  return settled === 0 ? null : counts.on_time / settled
}
