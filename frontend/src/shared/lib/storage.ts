type Area = 'localStorage' | 'sessionStorage'

/**
 * Acesso seguro ao storage (o `localStorage`, salvo indicação): modo privado, cota estourada ou storage bloqueado
 * nunca derrubam a tela — a leitura cai no fallback e a escrita é descartada.
 */
export function readJson<T>(key: string, fallback: T, area: Area = 'localStorage'): T {
  try {
    const raw = window[area].getItem(key)
    return raw === null ? fallback : (JSON.parse(raw) as T)
  } catch {
    return fallback
  }
}

export function writeJson(key: string, value: unknown, area: Area = 'localStorage'): void {
  try {
    window[area].setItem(key, JSON.stringify(value))
  } catch {
    /* storage indisponível — preferência só não persiste */
  }
}

export function removeKey(key: string, area: Area = 'localStorage'): void {
  try {
    window[area].removeItem(key)
  } catch {
    /* idem */
  }
}

/** Prefixo único das chaves do app no storage. */
export const STORAGE_PREFIX = 'rh:'
