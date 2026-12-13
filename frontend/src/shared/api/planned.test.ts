import { describe, expect, it } from 'vitest'
import { PLANNED } from './planned'
import { DAY_PERIODS, POLICIES_KEYED_BY_ASSIGNMENT, POLICY_KINDS, ROLES } from './schema'

describe('PLANNED', () => {
  it('toda rota prevista tem título em PT e Stage no formato N.M ou null (lacuna)', () => {
    for (const [key, ref] of Object.entries(PLANNED)) {
      expect(ref.title.trim().length, key).toBeGreaterThan(10)
      if (ref.stage !== null) expect(ref.stage, key).toMatch(/^\d+\.\d+$/)
    }
  })

  it('as lacunas sem Stage são as conhecidas do catálogo (A.9)', () => {
    const gaps = Object.entries(PLANNED)
      .filter(([, ref]) => ref.stage === null)
      .map(([key]) => key)
      .sort()
    expect(gaps).toEqual([
      'impersonation',
      'modules',
      'ownerEmailFix',
      'platformRestaurants',
      'restaurantList',
      'scheduleChanges',
      'unitEdit',
      'userList',
    ])
  })
})

describe('políticas de escala', () => {
  it('são nove, sem repetição', () => {
    expect(POLICY_KINDS).toHaveLength(9)
    expect(new Set(POLICY_KINDS).size).toBe(9)
  })

  it('as chaveadas por alocação são exatamente as do catálogo C.3', () => {
    expect([...POLICIES_KEYED_BY_ASSIGNMENT].sort()).toEqual(
      ['break_divergence', 'function_mismatch', 'over_coverage', 'overlap', 'unavailability'].sort(),
    )
    for (const policy of POLICIES_KEYED_BY_ASSIGNMENT) expect(POLICY_KINDS).toContain(policy)
  })
})

describe('literais do fio', () => {
  it('papéis e períodos na ordem canônica do backend', () => {
    expect(ROLES).toEqual(['platform_admin', 'owner', 'manager', 'hr', 'employee'])
    expect(DAY_PERIODS).toEqual(['morning', 'afternoon', 'night', 'overnight'])
  })
})
