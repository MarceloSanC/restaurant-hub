import { act, render, renderHook, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ACCENT_PRESETS, AppearanceProvider, useAppearance } from './appearance'

const KEY = 'rh:appearance'

/** matchMedia controlável: `setDark` troca a preferência do sistema e avisa os ouvintes. */
function installMatchMedia(initialDark: boolean) {
  let dark = initialDark
  const listeners = new Set<() => void>()
  const original = window.matchMedia
  window.matchMedia = ((query: string) => ({
    get matches() {
      return dark
    },
    media: query,
    onchange: null,
    addEventListener: (_: string, listener: () => void) => listeners.add(listener),
    removeEventListener: (_: string, listener: () => void) => listeners.delete(listener),
    addListener: () => {},
    removeListener: () => {},
    dispatchEvent: () => true,
  })) as unknown as typeof window.matchMedia
  return {
    setDark(next: boolean) {
      dark = next
      listeners.forEach((listener) => listener())
    },
    listenerCount: () => listeners.size,
    restore() {
      window.matchMedia = original
    },
  }
}

function Probe() {
  const { appearance, resolvedTheme, update, reset } = useAppearance()
  return (
    <div>
      <output aria-label="estado">{`${appearance.theme}/${appearance.accent}/${appearance.density}/${resolvedTheme}`}</output>
      <button type="button" onClick={() => update({ theme: 'dark' })}>
        escuro
      </button>
      <button type="button" onClick={() => update({ theme: 'light' })}>
        claro
      </button>
      <button type="button" onClick={() => update({ theme: 'system' })}>
        sistema
      </button>
      <button type="button" onClick={() => update({ accent: 'ocean' })}>
        oceano
      </button>
      <button type="button" onClick={() => update({ accent: 'brand' })}>
        marca
      </button>
      <button type="button" onClick={() => update({ density: 'compact' })}>
        compacto
      </button>
      <button type="button" onClick={reset}>
        restaurar
      </button>
    </div>
  )
}

const root = document.documentElement
const state = () => screen.getByLabelText('estado').textContent
const stored = () => JSON.parse(window.localStorage.getItem(KEY) ?? 'null') as unknown
const click = (name: string) => userEvent.setup().click(screen.getByRole('button', { name }))

let media: ReturnType<typeof installMatchMedia>

beforeEach(() => {
  media = installMatchMedia(false)
})

afterEach(() => {
  media.restore()
  root.classList.remove('dark')
  root.removeAttribute('data-density')
  root.style.removeProperty('--accent')
})

describe('AppearanceProvider', () => {
  it('default: tema claro mesmo com o sistema no modo escuro, acento da marca, densidade confortável', () => {
    media.setDark(true)
    render(<AppearanceProvider><Probe /></AppearanceProvider>)
    expect(state()).toBe('light/brand/comfortable/light')
    expect(root).not.toHaveClass('dark')
    expect(root.dataset.density).toBe('comfortable')
    expect(root.style.getPropertyValue('--accent')).toBe('')
    expect(window.localStorage.getItem(KEY)).toBeNull()
  })

  it('tema escuro: aplica a classe .dark e persiste', async () => {
    render(<AppearanceProvider><Probe /></AppearanceProvider>)
    await click('escuro')
    expect(state()).toBe('dark/brand/comfortable/dark')
    expect(root).toHaveClass('dark')
    expect(stored()).toEqual({ theme: 'dark', accent: 'brand', density: 'comfortable' })
    await click('claro')
    expect(root).not.toHaveClass('dark')
    expect(stored()).toMatchObject({ theme: 'light' })
  })

  it('densidade vai para data-density e persiste', async () => {
    render(<AppearanceProvider><Probe /></AppearanceProvider>)
    await click('compacto')
    expect(root.dataset.density).toBe('compact')
    expect(stored()).toMatchObject({ density: 'compact' })
  })

  it('acento: usa a cor do preset para o tema em vigor e remove ao voltar à marca', async () => {
    const ocean = ACCENT_PRESETS.find((preset) => preset.id === 'ocean')
    render(<AppearanceProvider><Probe /></AppearanceProvider>)
    await click('oceano')
    expect(root.style.getPropertyValue('--accent')).toBe(ocean?.light)
    await click('escuro')
    expect(root.style.getPropertyValue('--accent')).toBe(ocean?.dark)
    expect(stored()).toEqual({ theme: 'dark', accent: 'ocean', density: 'comfortable' })
    await click('marca')
    expect(root.style.getPropertyValue('--accent')).toBe('')
  })

  it('"system" segue o matchMedia, inclusive quando o sistema muda com o app aberto', () => {
    window.localStorage.setItem(KEY, JSON.stringify({ theme: 'system' }))
    media.setDark(true)
    render(<AppearanceProvider><Probe /></AppearanceProvider>)
    expect(state()).toBe('system/brand/comfortable/dark')
    expect(root).toHaveClass('dark')
    act(() => media.setDark(false))
    expect(state()).toBe('system/brand/comfortable/light')
    expect(root).not.toHaveClass('dark')
  })

  it('tema explícito ignora a preferência do sistema', async () => {
    media.setDark(true)
    render(<AppearanceProvider><Probe /></AppearanceProvider>)
    await click('claro')
    expect(root).not.toHaveClass('dark')
    act(() => media.setDark(true))
    expect(state()).toBe('light/brand/comfortable/light')
    await click('sistema')
    expect(root).toHaveClass('dark')
  })

  it('remove o ouvinte do matchMedia ao desmontar', () => {
    const { unmount } = render(<AppearanceProvider><Probe /></AppearanceProvider>)
    expect(media.listenerCount()).toBe(1)
    unmount()
    expect(media.listenerCount()).toBe(0)
  })

  it('lê a preferência salva e completa campos ausentes com o default', () => {
    window.localStorage.setItem(KEY, JSON.stringify({ theme: 'dark', accent: 'wine' }))
    render(<AppearanceProvider><Probe /></AppearanceProvider>)
    expect(state()).toBe('dark/wine/comfortable/dark')
    expect(root).toHaveClass('dark')
    expect(root.style.getPropertyValue('--accent')).toBe(ACCENT_PRESETS.find((p) => p.id === 'wine')?.dark)
  })

  it.each([
    ['valores fora do vocabulário', { theme: 'neon', accent: 'laranja', density: 'gigante' }],
    ['tipos errados', { theme: 1, accent: null, density: ['compact'] }],
    ['uma string', 'dark'],
    ['uma lista', ['dark']],
    ['null', null],
  ])('preferência salva inválida (%s) cai no default em vez de vazar para o DOM', (_, saved) => {
    window.localStorage.setItem(KEY, JSON.stringify(saved))
    render(<AppearanceProvider><Probe /></AppearanceProvider>)
    expect(state()).toBe('light/brand/comfortable/light')
    expect(root.dataset.density).toBe('comfortable')
    expect(root).not.toHaveClass('dark')
  })

  it('campo inválido não derruba os campos válidos ao lado', () => {
    window.localStorage.setItem(KEY, JSON.stringify({ theme: 'dark', accent: 'inexistente', density: 'compact' }))
    render(<AppearanceProvider><Probe /></AppearanceProvider>)
    expect(state()).toBe('dark/brand/compact/dark')
  })

  it('restaurar volta ao default, grava e limpa o DOM', async () => {
    window.localStorage.setItem(KEY, JSON.stringify({ theme: 'dark', accent: 'basil', density: 'compact' }))
    render(<AppearanceProvider><Probe /></AppearanceProvider>)
    await click('restaurar')
    expect(state()).toBe('light/brand/comfortable/light')
    expect(stored()).toEqual({ theme: 'light', accent: 'brand', density: 'comfortable' })
    expect(root).not.toHaveClass('dark')
    expect(root.dataset.density).toBe('comfortable')
    expect(root.style.getPropertyValue('--accent')).toBe('')
  })

  it('funciona sem matchMedia (navegador antigo): "system" vira claro', () => {
    media.restore()
    window.localStorage.setItem(KEY, JSON.stringify({ theme: 'system' }))
    const original = window.matchMedia
    // @ts-expect-error simula ambiente sem a API
    window.matchMedia = undefined
    try {
      render(<AppearanceProvider><Probe /></AppearanceProvider>)
      expect(state()).toBe('system/brand/comfortable/light')
    } finally {
      window.matchMedia = original
    }
  })

  it('storage que lança não impede a troca de tema (só não persiste)', async () => {
    const setItem = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('cheio', 'QuotaExceededError')
    })
    render(<AppearanceProvider><Probe /></AppearanceProvider>)
    await click('escuro')
    expect(root).toHaveClass('dark')
    setItem.mockRestore()
  })
})

describe('useAppearance', () => {
  it('fora do provider lança erro claro', () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    expect(() => renderHook(() => useAppearance())).toThrow('useAppearance precisa de <AppearanceProvider>')
    error.mockRestore()
  })

  it('update aceita patch parcial e preserva o resto', () => {
    const wrapper = ({ children }: { children: ReactNode }) => <AppearanceProvider>{children}</AppearanceProvider>
    const { result } = renderHook(() => useAppearance(), { wrapper })
    act(() => result.current.update({ density: 'compact' }))
    act(() => result.current.update({ accent: 'graphite' }))
    expect(result.current.appearance).toEqual({ theme: 'light', accent: 'graphite', density: 'compact' })
  })
})

describe('ACCENT_PRESETS', () => {
  it('ids únicos; só a marca não define cor própria', () => {
    expect(new Set(ACCENT_PRESETS.map((p) => p.id)).size).toBe(ACCENT_PRESETS.length)
    for (const preset of ACCENT_PRESETS) {
      if (preset.id === 'brand') expect([preset.light, preset.dark]).toEqual([null, null])
      else {
        expect(preset.light).toMatch(/^oklch\(/)
        expect(preset.dark).toMatch(/^oklch\(/)
      }
      expect(preset.label.length).toBeGreaterThan(0)
    }
  })
})
