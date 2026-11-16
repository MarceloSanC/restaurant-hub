/**
 * Pseudo-aleatório DETERMINÍSTICO para a demo: o mesmo id gera sempre o mesmo valor, então
 * sincronizar duas vezes devolve as mesmas marcações (a sincronização real é idempotente).
 */

/** FNV-1a de 32 bits com avalanche final — espalha bem ids sequenciais. */
export function hash(text: string): number {
  let h = 0x811c9dc5
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i)
    h = Math.imul(h, 0x01000193)
  }
  h ^= h >>> 16
  h = Math.imul(h, 0x85ebca6b)
  h ^= h >>> 13
  h = Math.imul(h, 0xc2b2ae35)
  h ^= h >>> 16
  return h >>> 0
}

/** Inteiro em `[min, max]` derivado da chave. */
export function pick(key: string, min: number, max: number): number {
  return min + (hash(key) % (max - min + 1))
}
