import { describe, expect, it } from 'vitest'
import type { ReorderPoint } from '@/shared/api/schema'
import { splitPoints } from './replenishment'

const point = (name: string, reorder_point: string, balance: string): ReorderPoint => ({
  ingredient_id: name,
  name,
  measure: 'kg',
  reorder_point,
  balance,
  shortfall: String(Math.max(Number(reorder_point) - Number(balance), 0)),
  reached: Number(balance) <= Number(reorder_point),
})

describe('splitPoints', () => {
  it('a repor: a maior parte do ponto que falta vem primeiro, qualquer que seja a medida', () => {
    const { reached } = splitPoints([
      point('Orégano (g)', '1000', '900'),
      point('No ponto', '5', '5'),
      point('Muçarela', '4', '-1'),
      point('Tomate', '30', '20'),
      point('Acabou e ficou negativo', '0', '-1'),
    ])
    expect(reached.map((p) => p.name)).toEqual(['Acabou e ficou negativo', 'Muçarela', 'Tomate', 'Orégano (g)', 'No ponto'])
  })

  it('acima do ponto fica à parte, por nome', () => {
    const { reached, above } = splitPoints([point('Vinagre', '1', '3'), point('Água', '1', '2')])
    expect(reached).toEqual([])
    expect(above.map((p) => p.name)).toEqual(['Água', 'Vinagre'])
  })
})
