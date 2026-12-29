import type { ClockPerson } from '@/shared/api/schema'

interface Named {
  id: string
  name: string
}

const words = (name: string) =>
  name
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toUpperCase()
    .split(/\s+/)
    .filter(Boolean)

const whole = (name: string) => words(name).join(' ')
/** "Ana Paula Souza" e "ANA SOUZA" são provavelmente a mesma pessoa. */
const ends = (name: string) => {
  const parts = words(name)
  return parts.length < 2 ? null : `${parts[0]} ${parts.at(-1)}`
}

/** O funcionário que parece ser a pessoa do relógio, só quando não há dúvida de qual. A pessoa confirma. */
export function suggestEmployee<T extends Named>(person: Pick<ClockPerson, 'name'>, candidates: readonly T[]): T | null {
  const { name } = person
  if (!name) return null
  const only = (matches: T[]) => (matches.length === 1 ? (matches[0] ?? null) : null)
  const same = candidates.filter((c) => whole(c.name) === whole(name))
  if (same.length > 0) return only(same)
  const outer = ends(name)
  return outer === null ? null : only(candidates.filter((c) => ends(c.name) === outer))
}
