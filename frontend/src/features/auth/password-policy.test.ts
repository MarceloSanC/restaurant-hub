import { describe, expect, it } from 'vitest'
import { newPasswordField, PASSWORD_MAX, PASSWORD_MIN } from '@/shared/lib/password'
import { passwordStrength } from './schemas'

/** OWASP ASVS 4.0.3 V2.1.1 (≥ 12), V2.1.2 (aceita até 128) e V2.1.9 (sem regra de composição). */
describe('política de senha do cliente', () => {
  it('recusa 11 caracteres e aceita 12', () => {
    expect(PASSWORD_MIN).toBe(12)
    expect(newPasswordField.safeParse('a'.repeat(11)).success).toBe(false)
    expect(newPasswordField.safeParse('a'.repeat(12)).success).toBe(true)
  })

  it('não exige composição: só letras minúsculas, só dígitos e frase com espaços passam', () => {
    for (const value of ['somenteletras', '123456789012', 'uma frase qualquer']) {
      expect(newPasswordField.safeParse(value).success).toBe(true)
    }
  })

  it('aceita até 128 caracteres e recusa 129', () => {
    expect(newPasswordField.safeParse('x'.repeat(PASSWORD_MAX)).success).toBe(true)
    expect(newPasswordField.safeParse('x'.repeat(PASSWORD_MAX + 1)).success).toBe(false)
  })

  it('conta caracteres, como o servidor, e não unidades UTF-16', () => {
    expect(newPasswordField.safeParse('🍕'.repeat(6)).success).toBe(false)
    expect(newPasswordField.safeParse('🍕'.repeat(PASSWORD_MAX)).success).toBe(true)
    expect(passwordStrength('🍕'.repeat(6))).toBe(0)
  })

  it('o medidor de força depende só do comprimento', () => {
    expect([passwordStrength('a'.repeat(11)), passwordStrength('a'.repeat(12)), passwordStrength('a'.repeat(16)), passwordStrength('a'.repeat(20))]).toEqual([0, 1, 2, 3])
    expect(passwordStrength('Aa1!Aa1!Aa1!')).toBe(passwordStrength('aaaaaaaaaaaa'))
  })
})
