import { render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@/shared/config/branding', () => ({
  branding: { appName: 'Marca', tagline: '', accentColor: 'oklch(0.5 0.2 300)' },
  applyBranding: () => {},
}))

const { AppearanceProvider } = await import('./appearance')

describe('aparência × branding white-label', () => {
  it('o acento padrão ("brand") mantém a cor da marca em vez de apagá-la', () => {
    render(
      <AppearanceProvider>
        <span />
      </AppearanceProvider>,
    )
    expect(document.documentElement.style.getPropertyValue('--accent')).toBe('oklch(0.5 0.2 300)')
  })
})
