import { describe, expect, it } from 'vitest'
import { suggestEmployee } from './match-person'

const team = [
  { id: 'e1', name: 'João Pereira' },
  { id: 'e2', name: 'Ana Paula Souza' },
  { id: 'e3', name: 'Ana Souza' },
  { id: 'e4', name: 'Bruno Lima' },
  { id: 'e5', name: 'Bruno Lima' },
  { id: 'e6', name: 'Gabi' },
]
const suggested = (name: string | null) => suggestEmployee({ name }, team)?.id ?? null

describe('suggestEmployee', () => {
  it('acha o mesmo nome sem ligar para acento, caixa e espaço', () => {
    expect(suggested('JOAO  PEREIRA')).toBe('e1')
    expect(suggested('ana paula souza')).toBe('e2')
    expect(suggested('GABI')).toBe('e6')
  })

  it('aceita nome do meio a mais só quando não há dúvida', () => {
    expect(suggested('JOAO CARLOS PEREIRA')).toBe('e1')
    // Duas Anas Souza: quem escolhe é a pessoa.
    expect(suggested('ANA MARIA SOUZA')).toBeNull()
  })

  it('não chuta entre homônimos, sem nome ou com nome de um só termo', () => {
    expect(suggested('BRUNO LIMA')).toBeNull()
    expect(suggested(null)).toBeNull()
    expect(suggested('')).toBeNull()
    expect(suggested('ANA')).toBeNull()
  })
})
