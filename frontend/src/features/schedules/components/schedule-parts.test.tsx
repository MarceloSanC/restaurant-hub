import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { DemandFill, OrphanBadge } from './schedule-parts'

describe('OrphanBadge (D-ORPHAN do backend)', () => {
  it('só aparece quando a função deixou de valer na unidade', () => {
    const { rerender } = render(<OrphanBadge demand={{ function_enabled_in_unit: true }} />)
    expect(screen.queryByText('Função fora da unidade')).not.toBeInTheDocument()
    rerender(<OrphanBadge demand={{ function_enabled_in_unit: false }} />)
    expect(screen.getByText('Função fora da unidade')).toHaveAttribute('title', expect.stringMatching(/reduzir ou retirar/))
  })
})

describe('DemandFill', () => {
  it('descreve vagas em aberto, completas e excedidas com texto', () => {
    const person = { assignment_id: 'a', employee_id: 'e', display_name: 'Ana', counts_toward_workload: true, function_exception: false, break_minutes: null, worked_minutes: 0 }
    const { rerender } = render(<DemandFill demand={{ quantity: 2, assignments: [person] }} />)
    expect(screen.getByText('— 1 em aberto')).toBeInTheDocument()
    rerender(<DemandFill demand={{ quantity: 1, assignments: [person] }} />)
    expect(screen.getByText('— completa')).toBeInTheDocument()
    rerender(<DemandFill demand={{ quantity: 0, assignments: [person] }} />)
    expect(screen.getByText('— 1 acima da demanda')).toBeInTheDocument()
  })
})
