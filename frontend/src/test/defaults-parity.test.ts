import { describe, expect, it } from 'vitest'
import { DEFAULT_SETTINGS } from '@/entities/schedule'
import { DEFAULT_SCHEDULING_SETTINGS } from '@/mocks/seed/defaults'

/**
 * `mocks/` não pode importar `entities/` (ADR 0.0.0001), então os defaults da validação de
 * escala existem em dois lugares. Este teste é o que impede os dois de divergirem.
 */
describe('defaults da configuração de escala', () => {
  it('a entity e a semente do mock declaram o mesmo calendário, as mesmas validações, o e-mail desligado e a versão 0', () => {
    expect(DEFAULT_SCHEDULING_SETTINGS.calendar).toEqual(DEFAULT_SETTINGS.calendar)
    expect(DEFAULT_SCHEDULING_SETTINGS.validation).toEqual(DEFAULT_SETTINGS.validation)
    // E-mail da publicação desligado até o dono ligar (migration 0011 do backend, Stage 4.6).
    expect(DEFAULT_SCHEDULING_SETTINGS.notify_on_publish).toBe(false)
    expect(DEFAULT_SETTINGS.notify_on_publish).toBe(false)
    // Versão 0 nos dois: o backend serve os defaults como "nunca gravada" (ADR 4.8.0001).
    expect(DEFAULT_SCHEDULING_SETTINGS.version).toBe(0)
    expect(DEFAULT_SETTINGS.version).toBe(0)
  })

  it('os defaults são os do backend (ADR 4.1.0003): 11 h de descanso, 10 h/dia, 44 h/semana', () => {
    const v = DEFAULT_SETTINGS.validation
    expect([v.min_rest_minutes, v.daily_cap_minutes, v.weekly_cap_minutes, v.workload_tolerance_minutes]).toEqual([660, 600, 2640, 0])
    expect(v.overlap).toEqual({ enabled: true, mode: 'block' })
    expect(v.workload_direction).toBe('excess')
  })
})
