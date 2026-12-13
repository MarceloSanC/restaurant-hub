import { describe, expect, it } from 'vitest'
import type { AssignmentResult, BandResult, Employee } from '@/shared/api/schema'
import { employeeTotals } from '../lib/schedule-view'
import { buildCandidates, filterCandidates } from './assign-candidates'

const person = (id: string, name: string, minutes = 240): AssignmentResult => ({
  assignment_id: `a-${id}`,
  employee_id: id,
  display_name: name,
  counts_toward_workload: true,
  function_exception: false,
  break_minutes: null,
  worked_minutes: minutes,
})

const lunch: BandResult = {
  band_id: 'lunch',
  schedule_id: 's1',
  operational_day: '2026-03-02',
  start: '2026-03-02T11:00:00', end: '2026-03-02T15:00:00', break_minutes: 0,
  demands: [
    { demand_id: 'd-wait', job_function_id: 'f1', job_function_name: 'Atendente', function_enabled_in_unit: true, quantity: 2, assignments: [person('ana', 'Ana', 630)] },
    { demand_id: 'd-cook', job_function_id: 'f2', job_function_name: 'Cozinheiro', function_enabled_in_unit: true, quantity: 1, assignments: [person('bia', 'Bia')] },
  ],
}
const bands = [lunch]

const employee = (id: string, name: string, overrides: Partial<Employee> = {}): Employee => ({
  id,
  tenant_id: 't',
  unit_id: 'u',
  name,
  workload_profile: { type: 'fixed', weekly_hours: '44' },
  shift_preference: null,
  job_function_ids: ['f1'],
  unavailabilities: [],
  active: true,
  user_id: null,
  ...overrides,
})

describe('candidatos a uma vaga', () => {
  it('só ativos, com as dicas; quem pode entrar sem ressalva vem primeiro', () => {
    const employees = [
      employee('zeca', 'Zeca', { job_function_ids: ['f9'] }),
      employee('ana', 'Ana'),
      employee('ivo', 'Ivo', { unavailabilities: [{ start: '2026-03-02T00:00:00', end: '2026-03-03T00:00' }] }),
      employee('gil', 'Gil', { workload_profile: { type: 'on_demand' } }),
      employee('off', 'Desligada', { active: false }),
    ]
    const candidates = buildCandidates(employees, lunch, lunch.demands[0]!, employeeTotals(bands))
    expect(candidates.map((c) => c.employee.name)).toEqual(['Gil', 'Zeca', 'Ivo', 'Ana'])
    expect(candidates.find((c) => c.employee.id === 'ana')).toMatchObject({ inBand: true, scheduledMinutes: 630, contractedMinutes: 2640 })
    expect(candidates.find((c) => c.employee.id === 'ivo')).toMatchObject({ unavailable: true, holdsFunction: true })
    expect(candidates.find((c) => c.employee.id === 'zeca')).toMatchObject({ holdsFunction: false, unavailable: false })
    expect(candidates.find((c) => c.employee.id === 'gil')).toMatchObject({ contractedMinutes: null, scheduledMinutes: 0 })
    expect(filterCandidates(candidates, ' ZE ').map((c) => c.employee.name)).toEqual(['Zeca'])
    expect(filterCandidates(candidates, '')).toHaveLength(4)
  })
})
