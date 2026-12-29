import type { AttendanceStatus, HubHours, HubOverview } from '@/shared/api/schema'
import { dateRange, type IsoDate } from '@/shared/lib/datetime'
import { compareBytes } from '@/shared/lib/utils'
import type { MockDb, MockUnit } from '../db'
import { buildAttendance } from './attendance'
import type { Period } from './params'
import { coverageByDay, plannedShifts, scheduledDays } from './shifts'

const sum = <T>(rows: readonly T[], pick: (row: T) => number) => rows.reduce((total, row) => total + pick(row), 0)

/**
 * Painéis do hub (Stages 8.1 e 8.2 do backend) derivados do estado do mock, com a conta de
 * `hub/domain/services/unit_panel.py`: dia sem escala é nulo, a carga é proporcional aos dias com escala,
 * e o turno que não se sabe sai dos dois lados da comparação.
 */
export function buildHubOverview(db: MockDb, tenantId: string, units: readonly MockUnit[], period: Period): HubOverview {
  const { firstDay, lastDay } = period
  const overview: HubOverview = { first_day: firstDay, last_day: lastDay, units: [], coverage: [], hours: [], on_demand: [], attendance: [] }

  for (const { id: unitId, name, timezone } of units) {
    const days = dateRange(firstDay, lastDay)
    const scheduled = scheduledDays(db, unitId, firstDay, lastDay)
    const report = buildAttendance(db, tenantId, unitId, period)
    overview.units.push({
      unit_id: unitId,
      name,
      timezone,
      days_without_schedule: days.length - scheduled.size,
      has_clock: report.sources.length > 0,
      covered_until: report.covered_until,
      last_sync_at: report.last_sync_at,
    })

    const coverage = new Map(coverageByDay(db, unitId, firstDay, lastDay).map((day) => [day.operational_day, day]))
    const shifts = plannedShifts(db, unitId, firstDay, lastDay)
    for (const day of days) {
      const known = scheduled.has(day)
      const ofDay = shifts.filter((s) => s.operational_day === day)
      const minutes = (keep: (s: (typeof shifts)[number]) => boolean) => (known ? sum(ofDay.filter(keep), (s) => s.planned_minutes) : null)
      overview.coverage.push({
        operational_day: day,
        unit_id: unitId,
        demanded_slots: known ? (coverage.get(day)?.demanded_slots ?? 0) : null,
        filled_slots: known ? (coverage.get(day)?.filled_slots ?? 0) : null,
      })
      overview.on_demand.push({
        operational_day: day,
        unit_id: unitId,
        fixed_minutes: minutes((s) => !s.on_demand && s.counts_toward_workload),
        extra_period_minutes: minutes((s) => !s.on_demand && !s.counts_toward_workload),
        on_demand_minutes: minutes((s) => s.on_demand),
      })
    }

    const counts = new Map<string, { operational_day: IsoDate; status: AttendanceStatus; count: number }>()
    for (const row of report.rows) {
      const key = `${row.operational_day}|${row.status}`
      const entry = counts.get(key) ?? { operational_day: row.operational_day, status: row.status, count: 0 }
      entry.count += 1
      counts.set(key, entry)
    }
    for (const entry of counts.values()) overview.attendance.push({ unit_id: unitId, ...entry })

    const hours: HubHours[] = []
    for (const employee of db.employees) {
      if (employee.unit_id !== unitId || !employee.active) continue
      const planned = shifts.filter((s) => s.employee_id === employee.id)
      const facts = report.rows.filter((r) => r.employee_id === employee.id)
      const profile = employee.workload_profile
      if (profile.type === 'on_demand' && planned.length === 0 && facts.length === 0) continue
      const settled = facts.filter((f) => f.status !== 'unscheduled')
      const known = settled.filter((f) => f.worked_minutes !== null)
      const outside = facts.filter((f) => f.status === 'unscheduled' && f.worked_minutes !== null)
      hours.push({
        unit_id: unitId,
        employee_id: employee.id,
        display_name: employee.name,
        on_demand: profile.type === 'on_demand',
        contracted_minutes:
          profile.type === 'fixed' && scheduled.size > 0 ? Math.round((Number(profile.weekly_hours) * 60 * scheduled.size) / 7) : null,
        scheduled_minutes: scheduled.size > 0 ? sum(planned, (s) => s.planned_minutes) : null,
        extra_period_minutes: scheduled.size > 0 ? sum(planned.filter((s) => !s.counts_toward_workload), (s) => s.planned_minutes) : null,
        worked_minutes: known.length > 0 ? sum(known, (f) => f.worked_minutes ?? 0) : null,
        compared_minutes: sum(known, (f) => f.planned_minutes),
        unknown_shifts: settled.length - known.length,
        unscheduled_minutes: outside.length > 0 ? sum(outside, (f) => f.worked_minutes ?? 0) : null,
      })
    }
    hours.sort((a, b) => compareBytes(a.display_name, b.display_name) || compareBytes(a.employee_id, b.employee_id))
    overview.hours.push(...hours)
  }

  const byDay = <T extends { operational_day: IsoDate; unit_id: string }>(a: T, b: T) =>
    compareBytes(a.operational_day, b.operational_day) || compareBytes(a.unit_id, b.unit_id)
  overview.coverage.sort(byDay)
  overview.on_demand.sort(byDay)
  overview.attendance.sort((a, b) => byDay(a, b) || compareBytes(a.status, b.status))
  return overview
}
