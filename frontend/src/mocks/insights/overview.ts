import type { AttendanceStatus, HubOverview } from '@/shared/api/planned'
import { daysBetween, type IsoDate } from '@/shared/lib/datetime'
import { compareBytes } from '@/shared/lib/utils'
import type { MockDb } from '../db'
import { buildAttendance } from './attendance'
import { coverageByDay, plannedShifts } from './shifts'

/**
 * Read models do hub (Stage 8.1) derivados do estado do mock: cobertura da demanda, horas
 * contratadas × escaladas × cumpridas, uso de extras e resumo do ponto. Cada linha carrega
 * `unit_id` — a "Unidade Geral" é o mesmo cálculo sobre todas as unidades do restaurante.
 */
export function buildHubOverview(
  db: MockDb,
  tenantId: string,
  unitIds: readonly string[],
  firstDay: IsoDate,
  lastDay: IsoDate,
): HubOverview {
  const overview: HubOverview = { first_day: firstDay, last_day: lastDay, coverage: [], hours: [], on_demand: [], attendance: [] }
  const days = daysBetween(firstDay, lastDay) + 1

  for (const unitId of unitIds) {
    for (const day of coverageByDay(db, unitId, firstDay, lastDay)) overview.coverage.push({ unit_id: unitId, ...day })

    const shifts = plannedShifts(db, unitId, firstDay, lastDay)
    const report = buildAttendance(db, tenantId, unitId, { firstDay, lastDay })

    const usage = new Map<IsoDate, { on_demand_minutes: number; fixed_minutes: number }>()
    const scheduled = new Map<string, number>()
    for (const shift of shifts) {
      const day = usage.get(shift.operational_day) ?? { on_demand_minutes: 0, fixed_minutes: 0 }
      if (shift.on_demand) day.on_demand_minutes += shift.planned_minutes
      else day.fixed_minutes += shift.planned_minutes
      usage.set(shift.operational_day, day)
      scheduled.set(shift.employee_id, (scheduled.get(shift.employee_id) ?? 0) + shift.planned_minutes)
    }
    for (const [operational_day, minutes] of usage) overview.on_demand.push({ operational_day, unit_id: unitId, ...minutes })

    const worked = new Map<string, number>()
    const counts = new Map<string, { operational_day: IsoDate; status: AttendanceStatus; count: number }>()
    for (const row of report.rows) {
      worked.set(row.employee_id, (worked.get(row.employee_id) ?? 0) + row.worked_minutes)
      const key = `${row.operational_day}|${row.status}`
      const entry = counts.get(key) ?? { operational_day: row.operational_day, status: row.status, count: 0 }
      entry.count += 1
      counts.set(key, entry)
    }
    for (const entry of counts.values()) overview.attendance.push({ unit_id: unitId, ...entry })

    for (const employee of db.employees) {
      if (employee.unit_id !== unitId || !employee.active) continue
      // A carga é semanal: num período de N dias vale N/7 da carga (4 semanas = 4 cargas).
      const contracted =
        employee.workload_profile.type === 'fixed'
          ? Math.round((Number(employee.workload_profile.weekly_hours) * 60 * days) / 7)
          : null
      const scheduledMinutes = scheduled.get(employee.id) ?? 0
      const workedMinutes = worked.get(employee.id) ?? 0
      if (contracted === null && scheduledMinutes === 0 && workedMinutes === 0) continue
      overview.hours.push({
        unit_id: unitId,
        employee_id: employee.id,
        display_name: employee.name,
        contracted_minutes: contracted,
        scheduled_minutes: scheduledMinutes,
        worked_minutes: workedMinutes,
      })
    }
  }

  const byDay = <T extends { operational_day: IsoDate; unit_id: string }>(a: T, b: T) =>
    compareBytes(a.operational_day, b.operational_day) || compareBytes(a.unit_id, b.unit_id)
  overview.coverage.sort(byDay)
  overview.on_demand.sort(byDay)
  overview.attendance.sort((a, b) => byDay(a, b) || compareBytes(a.status, b.status))
  overview.hours.sort((a, b) => compareBytes(a.display_name, b.display_name) || compareBytes(a.employee_id, b.employee_id))
  return overview
}
