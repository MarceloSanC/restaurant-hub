/**
 * Acesso seguro ao localStorage: modo privado, cota estourada ou storage bloqueado
 * nunca derrubam a tela — a leitura cai no fallback e a escrita é descartada.
 */
export function readJson<T>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(key)
    return raw === null ? fallback : (JSON.parse(raw) as T)
  } catch {
    return fallback
  }
}

export function writeJson(key: string, value: unknown): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(value))
  } catch {
    /* storage indisponível — preferência só não persiste */
  }
}

export function removeKey(key: string): void {
  try {
    window.localStorage.removeItem(key)
  } catch {
    /* idem */
  }
}

/** Prefixo único das chaves do app no storage. */
export const STORAGE_PREFIX = 'rh:'
