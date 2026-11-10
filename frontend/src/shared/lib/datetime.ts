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

/** `YYYY-MM-DD` → `Date` à meia-noite local (sem o deslocamento de `new Date(iso)`). */
export function parseIsoDate(iso: IsoDate): Date {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  if (!match) throw new Error(`data inválida: '${iso}'`)
  return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
}

/** ISO ingênuo (com ou sem segundos) → `Date` local. Lança se tiver offset. */
export function parseNaive(value: NaiveDateTime): Date {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(value)
  if (!match) throw new Error(`horário ingênuo inválido: '${value}'`)
  const [, y, mo, d, h, mi, s] = match
  return new Date(Number(y), Number(mo) - 1, Number(d), Number(h), Number(mi), Number(s ?? 0))
}

/** Normaliza para `YYYY-MM-DDTHH:mm:ss` (aceita sem segundos, como o `datetime-local`). */
export function normalizeNaive(value: string): NaiveDateTime {
  return toNaive(parseNaive(value))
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
  const d = parseNaive(value)
  d.setMinutes(d.getMinutes() + minutes)
  return toNaive(d)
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
  return Math.round((parseNaive(b).getTime() - parseNaive(a).getTime()) / 60_000)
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

/** Hoje (data local). */
export function today(): IsoDate {
  return toIsoDate(new Date())
}
