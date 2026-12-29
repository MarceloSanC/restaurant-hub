import { describe, expect, it } from 'vitest'
import type { Subscription } from '@/shared/api/schema'
import { lastCoveredDay, subscriptionNotice } from './status'

const make = (over: Partial<Subscription>): Subscription => ({
  tenant_id: 't',
  restaurant_name: 'Cantina',
  status: 'active',
  trial_ends_on: null,
  paid_through: '2026-12-20',
  suspends_on: null,
  cancelled_on: null,
  next_period: { starts_on: '2026-12-21', ends_on: '2027-01-20' },
  unit_count: 1,
  unit_price: null,
  monthly_amount: null,
  read_only: false,
  read_only_from: null,
  ...over,
})

describe('lastCoveredDay', () => {
  it('é o maior entre o teste e o pago; sem nenhum, não há prazo', () => {
    expect(lastCoveredDay(make({}))).toBe('2026-12-20')
    expect(lastCoveredDay(make({ trial_ends_on: '2027-01-05' }))).toBe('2027-01-05')
    expect(lastCoveredDay(make({ trial_ends_on: '2026-12-01' }))).toBe('2026-12-20')
    expect(lastCoveredDay(make({ paid_through: null, trial_ends_on: '2027-01-05' }))).toBe('2027-01-05')
    expect(lastCoveredDay(make({ paid_through: null }))).toBeNull()
  })
})

describe('subscriptionNotice', () => {
  it('em ordem não avisa nada', () => {
    expect(subscriptionNotice(make({}))).toBeNull()
    expect(subscriptionNotice(make({ status: 'trial', paid_through: null }))).toBeNull()
  })

  it('só consulta: suspensa ou cancelada, em tom de erro', () => {
    expect(subscriptionNotice(make({ status: 'suspended', read_only: true }))).toMatchObject({
      tone: 'negative',
      title: 'Assinatura suspensa: o restaurante só pode consultar',
    })
    expect(subscriptionNotice(make({ status: 'cancelled', read_only: true }))?.title).toMatch(/^Assinatura cancelada/)
  })

  it('com data marcada, avisa antes: em atraso e em cancelamento já pedido', () => {
    const overdue = subscriptionNotice(make({ status: 'overdue', read_only_from: '2026-12-28' }))
    expect(overdue).toMatchObject({ tone: 'warning', title: 'Assinatura em atraso' })
    expect(overdue?.text).toContain('28/12/2026')
    expect(subscriptionNotice(make({ cancelled_on: '2026-12-21', read_only_from: '2026-12-21' }))?.title).toBe('Assinatura cancelada')
  })

  it('com o bloqueio desligado, diz a situação sem falar em consulta', () => {
    const texts = [
      subscriptionNotice(make({ status: 'overdue' })),
      subscriptionNotice(make({ status: 'suspended' })),
      subscriptionNotice(make({ status: 'cancelled', cancelled_on: '2026-12-21' })),
    ]
    for (const notice of texts) {
      expect(notice?.tone).toBe('warning')
      expect(`${notice?.title} ${notice?.text}`).not.toMatch(/consulta/)
      expect(notice?.text).toMatch(/\d{2}\/\d{2}\/\d{4}/)
    }
  })
})
