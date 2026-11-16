import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { ACCENT_PRESETS } from '@/shared/theme/appearance'
import { renderPage } from '@/test/render'
import { AppearancePage } from './AppearancePage'

const render = () => renderPage(<AppearancePage />, { route: '/configuracoes/aparencia', path: '/configuracoes/aparencia', as: 'employee' })

const stored = () => JSON.parse(window.localStorage.getItem('rh:appearance') ?? '{}') as Record<string, string>

describe('AppearancePage', () => {
  it('começa no padrão: tema do sistema, acento da marca e densidade confortável', async () => {
    await render()
    expect(await screen.findByRole('radio', { name: /sistema/i })).toBeChecked()
    expect(screen.getByRole('radio', { name: /terracota \(padrão\)/i })).toBeChecked()
    expect(screen.getByRole('radio', { name: /confortável/i })).toBeChecked()
    expect(screen.getAllByRole('radio')).toHaveLength(3 + ACCENT_PRESETS.length + 2)
    expect(screen.getByRole('button', { name: 'Restaurar aparência padrão' })).toBeDisabled()
  })

  it('aplica o tema escolhido na hora e o guarda no navegador', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('radio', { name: /escuro/i }))
    expect(document.documentElement).toHaveClass('dark')
    expect(stored().theme).toBe('dark')
    await user.click(screen.getByRole('radio', { name: /claro/i }))
    expect(document.documentElement).not.toHaveClass('dark')
    expect(screen.getByRole('radio', { name: /claro/i })).toBeChecked()
  })

  it('troca a cor de destaque e a densidade', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('radio', { name: 'Oceano' }))
    expect(document.documentElement.style.getPropertyValue('--accent')).toBe('oklch(0.52 0.13 240)')
    expect(screen.getByRole('radio', { name: 'Oceano' })).toBeChecked()
    await user.click(screen.getByRole('radio', { name: /compacta/i }))
    expect(document.documentElement.dataset.density).toBe('compact')
    expect(stored()).toMatchObject({ accent: 'ocean', density: 'compact' })
  })

  it('restaura a aparência padrão', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('radio', { name: /escuro/i }))
    await user.click(screen.getByRole('radio', { name: 'Vinho' }))
    await user.click(screen.getByRole('radio', { name: /compacta/i }))
    await user.click(screen.getByRole('button', { name: 'Restaurar aparência padrão' }))
    expect(screen.getByRole('radio', { name: /sistema/i })).toBeChecked()
    expect(screen.getByRole('radio', { name: /terracota \(padrão\)/i })).toBeChecked()
    expect(document.documentElement).not.toHaveClass('dark')
    expect(document.documentElement.style.getPropertyValue('--accent')).toBe('')
    expect(document.documentElement.dataset.density).toBe('comfortable')
    expect(stored()).toEqual({ theme: 'system', accent: 'brand', density: 'comfortable' })
  })
})
