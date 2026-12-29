/**
 * Datas e horários "de parede" (ingênuos, sem fuso).
 *
 * O backend trafega indisponibilidades e escala como ISO **sem offset**
 * (`2026-11-10T08:00:00`) no horário da unidade, e recusa valor com offset (422).
 * Aqui eles viram `Date` no fuso LOCAL do navegador só para aritmética e formatação,
 * e voltam ao fio sem nunca passar por `toISOString()` (que converteria para UTC).
 */

export type IsoDate = string // YYYY-MM-DD
export type NaiveDateTime = string // YYYY-MM-DDTHH:mm:ss

export const WEEKDAYS = [
  'monday',
  'tuesday',
  'wednesday',
  'thursday',
  'friday',
  'saturday',
  'sunday',
] as const
export type Weekday = (typeof WEEKDAYS)[number]

const pad = (n: number, size = 2) => String(n).padStart(size, '0')

/** `Date` local → `YYYY-MM-DD`. */
export function toIsoDate(date: Date): IsoDate {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/** `Date` local → `YYYY-MM-DDTHH:mm:ss` (ingênuo). */
export function toNaive(date: Date): NaiveDateTime {
  return `${toIsoDate(date)}T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

/**
 * Campos de parede como instante UTC. Toda ARITMÉTICA (somar minutos, medir duração)
 * passa por aqui: o horário é o da unidade, então o horário de verão do fuso do
 * navegador não pode esticar nem encolher um turno (o backend calcula `end - start`
 * com datetimes ingênuos). Também é o que recusa data fora do calendário (31/02).
 */
function wallClockMs(parts: readonly number[]): number | null {
  const [y = 0, mo = 0, d = 0, h = 0, mi = 0, s = 0] = parts
  if (y < 1000 || h > 23 || mi > 59 || s > 59) return null
  const ms = Date.UTC(y, mo - 1, d, h, mi, s)
  const back = new Date(ms)
  return back.getUTCFullYear() === y && back.getUTCMonth() === mo - 1 && back.getUTCDate() === d ? ms : null
}

function dateParts(iso: IsoDate): number[] {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  const parts = match ? match.slice(1).map(Number) : []
  if (!match || wallClockMs(parts) === null) throw new Error(`data inválida: '${iso}'`)
  return parts
}

/** Campos numéricos + instante de parede de um ingênuo; lança se tiver offset ou não existir. */
function readNaive(value: NaiveDateTime): { parts: number[]; ms: number } {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(value)
  const parts = match ? match.slice(1).map((part) => Number(part ?? 0)) : []
  const ms = match ? wallClockMs(parts) : null
  if (ms === null) throw new Error(`horário ingênuo inválido: '${value}'`)
  return { parts, ms }
}

/** Instante UTC "de parede" → `YYYY-MM-DDTHH:mm:ss`. */
function wallClockToNaive(ms: number): NaiveDateTime {
  const d = new Date(ms)
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}T${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())}`
}

/** `YYYY-MM-DD` → `Date` à meia-noite local (sem o deslocamento de `new Date(iso)`). */
export function parseIsoDate(iso: IsoDate): Date {
  const [y = 0, mo = 0, d = 0] = dateParts(iso)
  return new Date(y, mo - 1, d)
}

/** ISO ingênuo (com ou sem segundos) → `Date` local. Lança se tiver offset. */
export function parseNaive(value: NaiveDateTime): Date {
  const [y = 0, mo = 0, d = 0, h = 0, mi = 0, s = 0] = readNaive(value).parts
  return new Date(y, mo - 1, d, h, mi, s)
}

/** Normaliza para `YYYY-MM-DDTHH:mm:ss` (aceita sem segundos, como o `datetime-local`). */
export function normalizeNaive(value: string): NaiveDateTime {
  return wallClockToNaive(readNaive(value).ms)
}

/** Junta data e `HH:mm` num ingênuo; `dayOffset` desloca a data (turno que cruza a meia-noite). */
export function combine(date: IsoDate, time: string, dayOffset = 0): NaiveDateTime {
  const base = parseIsoDate(date)
  base.setDate(base.getDate() + dayOffset)
  const [h, m] = time.split(':')
  return `${toIsoDate(base)}T${pad(Number(h ?? 0))}:${pad(Number(m ?? 0))}:00`
}

export function addDays(iso: IsoDate, days: number): IsoDate {
  const d = parseIsoDate(iso)
  d.setDate(d.getDate() + days)
  return toIsoDate(d)
}

export function addMinutes(value: NaiveDateTime, minutes: number): NaiveDateTime {
  return wallClockToNaive(readNaive(value).ms + minutes * 60_000)
}

/** Dias corridos de `from` a `to` (inteiro; negativo se `to` vem antes). */
export function daysBetween(from: IsoDate, to: IsoDate): number {
  return Math.round((parseIsoDate(to).getTime() - parseIsoDate(from).getTime()) / 86_400_000)
}

/** Lista inclusiva de datas entre `from` e `to`. */
export function dateRange(from: IsoDate, to: IsoDate): IsoDate[] {
  const out: IsoDate[] = []
  for (let d = from; d <= to; d = addDays(d, 1)) out.push(d)
  return out
}

/** Dia da semana (literal do backend) de uma data ISO. */
export function weekdayOf(iso: IsoDate): Weekday {
  const js = parseIsoDate(iso).getDay() // 0 = domingo
  return WEEKDAYS[(js + 6) % 7] as Weekday
}

/** Data mais recente ≤ `iso` que cai em `weekStart` (início do período que contém `iso`). */
export function startOfWeek(iso: IsoDate, weekStart: Weekday): IsoDate {
  const offset = (WEEKDAYS.indexOf(weekdayOf(iso)) - WEEKDAYS.indexOf(weekStart) + 7) % 7
  return addDays(iso, -offset)
}

/** Primeiro dia do mês de `iso`. */
export function startOfMonth(iso: IsoDate): IsoDate {
  return `${iso.slice(0, 7)}-01`
}

/** Último dia do mês de `iso`. */
export function endOfMonth(iso: IsoDate): IsoDate {
  const d = parseIsoDate(startOfMonth(iso))
  d.setMonth(d.getMonth() + 1)
  d.setDate(0)
  return toIsoDate(d)
}

/** Minutos entre dois ingênuos (b − a). */
export function minutesBetween(a: NaiveDateTime, b: NaiveDateTime): number {
  return Math.round((readNaive(b).ms - readNaive(a).ms) / 60_000)
}

/** `HH:mm` de um ingênuo. */
export function timeOf(value: NaiveDateTime): string {
  return value.slice(11, 16)
}

/** Data de um ingênuo. */
export function dateOf(value: NaiveDateTime): IsoDate {
  return value.slice(0, 10)
}

/**
 * Dia operacional de um instante: antes do corte (`HH:mm`, default 05:00) o instante
 * pertence ao dia anterior — o turno das 02:00 de sábado conta como sexta
 * (ADR 4.1.0002 do backend). Exatamente no corte, já é o dia novo.
 */
export function operationalDayOf(value: NaiveDateTime, dayCutoff = '05:00'): IsoDate {
  const date = dateOf(value)
  return timeOf(value) < dayCutoff ? addDays(date, -1) : date
}

/** O relógio da parede num fuso, agora ou no instante dado: `2026-12-18T23:30:00`. */
export function naiveIn(timezone: string, instant: Date = new Date()): NaiveDateTime {
  try {
    // `sv-SE` escreve `AAAA-MM-DD HH:mm:ss`.
    return new Intl.DateTimeFormat('sv-SE', { timeZone: timezone, dateStyle: 'short', timeStyle: 'medium' })
      .format(instant)
      .replace(' ', 'T')
  } catch {
    return toNaive(instant) // fuso que este navegador não conhece
  }
}

/** Hoje no fuso da unidade: quem abre a tela de longe não vê o dia do próprio relógio. */
export function todayIn(timezone: string): IsoDate {
  try {
    // `en-CA` escreve a data como AAAA-MM-DD.
    return new Intl.DateTimeFormat('en-CA', { timeZone: timezone, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date())
  } catch {
    return today() // fuso que este navegador não conhece
  }
}

/** Hoje (data local). */
export function today(): IsoDate {
  return toIsoDate(new Date())
}
