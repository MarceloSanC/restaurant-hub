import { createContext, use, useEffect, useMemo, useState, type ReactNode } from 'react'
import { branding } from '@/shared/config/branding'
import { readJson, STORAGE_PREFIX, writeJson } from '@/shared/lib/storage'

/**
 * Aparência customizável pelo usuário (Configurações → Aparência): tema, cor de acento
 * e densidade. Preferência POR NAVEGADOR (localStorage) — é conforto visual, não dado
 * do restaurante, então não precisa de backend.
 */
export type ThemePreference = 'light' | 'dark' | 'system'
export type Density = 'comfortable' | 'compact'

export interface AccentPreset {
  id: string
  label: string
  /** `null` = usa o acento do tema/branding. */
  light: string | null
  dark: string | null
}

export const ACCENT_PRESETS: readonly AccentPreset[] = [
  { id: 'brand', label: 'Terracota (padrão)', light: null, dark: null },
  { id: 'basil', label: 'Manjericão', light: 'oklch(0.52 0.12 150)', dark: 'oklch(0.72 0.13 150)' },
  { id: 'ocean', label: 'Oceano', light: 'oklch(0.52 0.13 240)', dark: 'oklch(0.72 0.11 240)' },
  { id: 'wine', label: 'Vinho', light: 'oklch(0.48 0.15 10)', dark: 'oklch(0.7 0.14 10)' },
  { id: 'graphite', label: 'Grafite', light: 'oklch(0.35 0.01 260)', dark: 'oklch(0.85 0.01 260)' },
]

export interface Appearance {
  theme: ThemePreference
  accent: string
  density: Density
}

const KEY = `${STORAGE_PREFIX}appearance`
// Claro por padrão (issue #17): o modo escuro do sistema só vale para quem escolher "Sistema".
export const DEFAULT_APPEARANCE: Appearance = { theme: 'light', accent: 'brand', density: 'comfortable' }

interface AppearanceContextValue {
  appearance: Appearance
  /** Tema efetivamente aplicado (resolve `system`). */
  resolvedTheme: 'light' | 'dark'
  update: (patch: Partial<Appearance>) => void
  reset: () => void
}

const AppearanceContext = createContext<AppearanceContextValue | null>(null)

function systemPrefersDark(): boolean {
  return typeof window.matchMedia === 'function' && window.matchMedia('(prefers-color-scheme: dark)').matches
}

/** Preferência salva → só os campos com valor conhecido (storage editado à mão ou de versão antiga). */
function readStored(): Appearance {
  const raw: unknown = readJson<unknown>(KEY, null)
  const saved = typeof raw === 'object' && raw !== null ? (raw as Record<string, unknown>) : {}
  return {
    theme: saved.theme === 'light' || saved.theme === 'dark' || saved.theme === 'system' ? saved.theme : DEFAULT_APPEARANCE.theme,
    accent: ACCENT_PRESETS.some((preset) => preset.id === saved.accent) ? (saved.accent as string) : DEFAULT_APPEARANCE.accent,
    density: saved.density === 'comfortable' || saved.density === 'compact' ? saved.density : DEFAULT_APPEARANCE.density,
  }
}

export function AppearanceProvider({ children }: { children: ReactNode }) {
  const [appearance, setAppearance] = useState<Appearance>(readStored)
  const [systemDark, setSystemDark] = useState(systemPrefersDark)

  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const onChange = () => setSystemDark(mq.matches)
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [])

  const resolvedTheme: 'light' | 'dark' =
    appearance.theme === 'system' ? (systemDark ? 'dark' : 'light') : appearance.theme

  useEffect(() => {
    const root = document.documentElement
    root.classList.toggle('dark', resolvedTheme === 'dark')
    root.dataset.density = appearance.density
    const preset = ACCENT_PRESETS.find((p) => p.id === appearance.accent)
    const value = preset ? (resolvedTheme === 'dark' ? preset.dark : preset.light) : null
    if (value) root.style.setProperty('--accent', value)
    else if (branding.accentColor) root.style.setProperty('--accent', branding.accentColor)
    else root.style.removeProperty('--accent')
  }, [resolvedTheme, appearance.density, appearance.accent])

  const value = useMemo<AppearanceContextValue>(
    () => ({
      appearance,
      resolvedTheme,
      update: (patch) =>
        setAppearance((prev) => {
          const next = { ...prev, ...patch }
          writeJson(KEY, next)
          return next
        }),
      reset: () => {
        writeJson(KEY, DEFAULT_APPEARANCE)
        setAppearance(DEFAULT_APPEARANCE)
      },
    }),
    [appearance, resolvedTheme],
  )

  return <AppearanceContext value={value}>{children}</AppearanceContext>
}

export function useAppearance(): AppearanceContextValue {
  const ctx = use(AppearanceContext)
  if (!ctx) throw new Error('useAppearance precisa de <AppearanceProvider>')
  return ctx
}
