import { describe, expect, it } from 'vitest'
import type { MyShift } from '@/shared/api/planned'
import { shiftMoments, shiftsByDay, shiftTime, totalMinutes, weekDays, weekOf } from './model'

const shift = (id: string, day: string, start: string, end: string, minutes = 300): MyShift => ({
  schedule_id: 's',
  band_id: `b-${id}`,
  assignment_id: id,
  employee_id: 'ana',
  unit_id: 'u',
  operational_day: day,
  start,
  end,
  job_function_id: 'f',
  job_function_name: 'Atendente',
  worked_minutes: minutes,
})

const shifts = [
  shift('wed', '2026-03-04', '2026-03-04T18:00:00', '2026-03-05T01:00:00', 390),
  shift('mon', '2026-03-02', '2026-03-02T11:00:00', '2026-03-02T15:00:00', 210),
  shift('tue', '2026-03-03', '2026-03-03T11:00:00', '2026-03-03T15:00:00', 210),
  shift('tue-night', '2026-03-03', '2026-03-03T18:00:00', '2026-03-03T23:00:00'),
]

describe('minha escala — modelo', () => {
  it('resolve a semana pela URL, com fallback para a semana de hoje', () => {
    expect(weekOf(null, '2026-03-04', 'monday')).toBe('2026-03-02')
    expect(weekOf('2026-03-11', '2026-03-04', 'monday')).toBe('2026-03-09') // qualquer dia da semana serve
    expect(weekOf('2026-03-11', '2026-03-04', 'sunday')).toBe('2026-03-08')
    expect(weekOf('2026-13-40', '2026-03-04', 'monday')).toBe('2026-03-02')
    expect(weekOf('semana-que-vem', '2026-03-04', 'monday')).toBe('2026-03-02')
    expect(weekDays('2026-03-02')).toEqual(['2026-03-02', '2026-03-03', '2026-03-04', '2026-03-05', '2026-03-06', '2026-03-07', '2026-03-08'])
  })

  it('formata o turno e soma as horas que o servidor calculou', () => {
    expect(shiftTime(shifts[1]!)).toBe('11:00 – 15:00')
    expect(shiftTime(shifts[0]!)).toBe('18:00 – 01:00 (+1)')
    expect(totalMinutes(shifts)).toBe(1110)
  })

  it('agrupa por dia operacional, em ordem', () => {
    expect(shiftsByDay(shifts).map((g) => [g.day, g.shifts.map((s) => s.assignment_id)])).toEqual([
      ['2026-03-02', ['mon']],
      ['2026-03-03', ['tue', 'tue-night']],
      ['2026-03-04', ['wed']],
    ])
  })

  it('situa cada turno em relação a agora: encerrado, em andamento, o próximo, futuro', () => {
    const during = shiftMoments(shifts, '2026-03-03T12:30:00')
    expect(Object.fromEntries(during)).toEqual({ mon: 'past', tue: 'now', 'tue-night': 'next', wed: 'upcoming' })
    const between = shiftMoments(shifts, '2026-03-03T16:00:00')
    expect(Object.fromEntries(between)).toEqual({ mon: 'past', tue: 'past', 'tue-night': 'next', wed: 'upcoming' })
    expect([...shiftMoments(shifts, '2026-03-09T00:00:00').values()]).toEqual(['past', 'past', 'past', 'past'])
    // Exatamente no fim o turno já encerrou; exatamente no início já está em andamento.
    expect(shiftMoments(shifts, '2026-03-03T15:00:00').get('tue')).toBe('past')
    expect(shiftMoments(shifts, '2026-03-03T11:00:00').get('tue')).toBe('now')
  })
})
