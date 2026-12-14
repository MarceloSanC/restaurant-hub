import type {
  AssignmentResult,
  BandResult,
  CalendarResult,
  MySchedule,
  MyShift,
  ScheduleResult,
  ScheduleSummary,
  Violation,
} from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import { compareBytes } from '@/shared/lib/utils'
import type { MockBand, MockSchedule } from '../db'
import { isActive, workedMinutes, type StaffView } from './model'

/**
 * Projeções de leitura (`application/dtos/results.py` do backend). RECONCILIAÇÃO NA
 * LEITURA: a alocação de registro que não está ativo é omitida em toda leitura (a vaga
 * lê-se descoberta). Nome de exibição = o atual; função fora do catálogo sai com nome
 * `null`. Ordem determinística: faixas por (início, id); demandas por (função, id);
 * alocações por (nome, id); turnos por (início, id da alocação); escalas por first_day.
 */
export function toSummary(schedule: MockSchedule): ScheduleSummary {
  const { schedule_id, unit_id, first_day, last_day, version } = schedule.summary
  return { schedule_id, unit_id, first_day, last_day, version }
}

function toBand(schedule: MockSchedule, band: MockBand, staff: StaffView): BandResult {
  return {
    band_id: band.band_id,
    schedule_id: schedule.summary.schedule_id,
    operational_day: band.operational_day,
    start: band.time_range.start,
    end: band.time_range.end,
    break_minutes: band.time_range.break_minutes,
    demands: [...band.demands]
      .sort((a, b) => compareBytes(a.job_function_id, b.job_function_id) || compareBytes(a.demand_id, b.demand_id))
      .map((demand) => ({
        demand_id: demand.demand_id,
        job_function_id: demand.job_function_id,
        job_function_name: staff.functionNames.get(demand.job_function_id) ?? null,
        function_enabled_in_unit: staff.enabledFunctions.has(demand.job_function_id),
        quantity: demand.quantity,
        assignments: demand.assignments
          .filter((a) => isActive(staff, a.employee_id))
          .map<AssignmentResult>((a) => ({
            assignment_id: a.assignment_id,
            employee_id: a.employee_id,
            display_name: staff.members.get(a.employee_id)?.display_name ?? '',
            counts_toward_workload: a.counts_toward_workload,
            function_exception: a.function_exception,
            break_minutes: a.break_minutes,
            worked_minutes: workedMinutes(band, a),
          }))
          .sort((a, b) => compareBytes(a.display_name, b.display_name) || compareBytes(a.assignment_id, b.assignment_id)),
      })),
  }
}

function bandsOf(schedules: MockSchedule[], staff: StaffView, firstDay?: IsoDate, lastDay?: IsoDate): BandResult[] {
  return schedules
    .flatMap((schedule) =>
      schedule.bands
        .filter((band) => !firstDay || !lastDay || (firstDay <= band.operational_day && band.operational_day <= lastDay))
        .map((band) => toBand(schedule, band, staff)),
    )
    .sort((a, b) => compareBytes(a.start, b.start) || compareBytes(a.band_id, b.band_id))
}

export function toScheduleResult(schedule: MockSchedule, staff: StaffView, violations: Violation[]): ScheduleResult {
  return { summary: toSummary(schedule), bands: bandsOf([schedule], staff), violations }
}

/** As escalas que cruzam o recorte e as faixas cujo dia operacional cai nele. */
export function toCalendarResult(firstDay: IsoDate, lastDay: IsoDate, schedules: MockSchedule[], staff: StaffView): CalendarResult {
  return {
    first_day: firstDay,
    last_day: lastDay,
    schedules: [...schedules].sort((a, b) => compareBytes(a.summary.first_day, b.summary.first_day)).map(toSummary),
    bands: bandsOf(schedules, staff, firstDay, lastDay),
  }
}

/** Os turnos dos registros `mine` ATIVOS cujo dia operacional cai no recorte (uma unidade). */
export function toMyShifts(
  firstDay: IsoDate,
  lastDay: IsoDate,
  schedules: MockSchedule[],
  mine: Set<string>,
  staff: StaffView,
): MyShift[] {
  return schedules.flatMap((schedule) =>
    schedule.bands
      .filter((band) => firstDay <= band.operational_day && band.operational_day <= lastDay)
      .flatMap((band) =>
        band.demands.flatMap((demand) =>
          demand.assignments
            .filter((a) => mine.has(a.employee_id) && isActive(staff, a.employee_id))
            .map<MyShift>((a) => ({
              schedule_id: schedule.summary.schedule_id,
              band_id: band.band_id,
              assignment_id: a.assignment_id,
              employee_id: a.employee_id,
              operational_day: band.operational_day,
              start: band.time_range.start,
              end: band.time_range.end,
              job_function_id: demand.job_function_id,
              job_function_name: staff.functionNames.get(demand.job_function_id) ?? null,
              worked_minutes: workedMinutes(band, a),
            })),
        ),
      ),
  )
}

export function toMySchedule(firstDay: IsoDate, lastDay: IsoDate, shifts: MyShift[]): MySchedule {
  return {
    first_day: firstDay,
    last_day: lastDay,
    shifts: [...shifts].sort((a, b) => compareBytes(a.start, b.start) || compareBytes(a.assignment_id, b.assignment_id)),
  }
}
