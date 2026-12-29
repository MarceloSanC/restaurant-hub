import { CircleCheck, CircleHelp, ClockAlert, ClockPlus, Hourglass, LogOut, UserX, type LucideIcon } from 'lucide-react'
import type { AttendanceStatus } from '@/shared/api/schema'

/**
 * Vocabulário do previsto × realizado (Step 7), compartilhado pelo relatório de ponto e
 * pelo hub. As situações são as de `attendance.md` §5.1 do backend.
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
  'incomplete',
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
  incomplete: {
    label: 'Batida esquecida',
    plural: 'Batidas esquecidas',
    description: 'Falta uma marcação no turno: não se sabe quanto a pessoa trabalhou.',
    tone: 'warning',
    icon: CircleHelp,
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
    description: 'Turno futuro, em andamento, ainda não lido do relógio ou de quem não está ligado a ele.',
    tone: 'neutral',
    icon: Hourglass,
  },
}

/** Contagem por status com todos os status presentes (zero quando não há linha). */
export function emptyAttendanceCounts(): Record<AttendanceStatus, number> {
  return { on_time: 0, late: 0, early_leave: 0, absent: 0, incomplete: 0, unscheduled: 0, pending: 0 }
}

/**
 * Turnos escalados de que já se sabe o desfecho. Ficam fora o pendente, a batida esquecida (quem mostra a
 * pontualidade mostra quantas são: esquecer a batida não pode melhorá-la em silêncio) e o fora da escala.
 */
export function settledShifts(counts: Record<AttendanceStatus, number>): number {
  return counts.on_time + counts.late + counts.early_leave + counts.absent
}

/** Turnos cumpridos no horário ÷ turnos apurados; `null` sem nenhum apurado. */
export function punctualityOf(counts: Record<AttendanceStatus, number>): number | null {
  const settled = settledShifts(counts)
  return settled === 0 ? null : counts.on_time / settled
}
