import { format as fnsFormat } from 'date-fns'
import { ptBR } from 'date-fns/locale'
import { parseIsoDate, parseNaive, type IsoDate, type NaiveDateTime } from './datetime'

/**
 * Formatadores PT-BR. Regra: número, data e duração na UI saem SÓ daqui — nenhum
 * componente monta "7h30" ou "seg, 10/11" à mão.
 */
export const LOCALE = 'pt-BR'
export const DASH = '—'

function safe(fn: () => string): string {
  try {
    return fn()
  } catch {
    return DASH
  }
}

/** `2026-11-10` → `10/11/2026`. */
export const formatDate = (iso: IsoDate | null | undefined): string =>
  iso ? safe(() => fnsFormat(parseIsoDate(iso), 'dd/MM/yyyy')) : DASH

/** `2026-11-10` → `terça, 10/11`. */
export const formatDayShort = (iso: IsoDate): string =>
  safe(() => fnsFormat(parseIsoDate(iso), 'EEE, dd/MM', { locale: ptBR }))

/** `2026-11-10` → `terça`. */
export const formatWeekdayShort = (iso: IsoDate): string =>
  safe(() => fnsFormat(parseIsoDate(iso), 'EEE', { locale: ptBR }))

/** `2026-11-10` → `terça-feira, 10 de novembro`. */
export const formatDayLong = (iso: IsoDate): string =>
  safe(() => fnsFormat(parseIsoDate(iso), "EEEE, d 'de' MMMM", { locale: ptBR }))

/** `2026-11-10` → `novembro de 2026`. */
export const formatMonth = (iso: IsoDate): string =>
  safe(() => fnsFormat(parseIsoDate(iso), "MMMM 'de' yyyy", { locale: ptBR }))

/** Intervalo de datas: `10/11 – 16/11/2026`. */
export const formatDateRange = (from: IsoDate, to: IsoDate): string =>
  safe(() => `${fnsFormat(parseIsoDate(from), 'dd/MM')} – ${fnsFormat(parseIsoDate(to), 'dd/MM/yyyy')}`)

/** Ingênuo → `10/11/2026 08:00`. */
export const formatDateTime = (value: NaiveDateTime | null | undefined): string =>
  value ? safe(() => fnsFormat(parseNaive(value), 'dd/MM/yyyy HH:mm')) : DASH

/** Ingênuo → `08:00`. */
export const formatTime = (value: NaiveDateTime | null | undefined): string =>
  value ? safe(() => fnsFormat(parseNaive(value), 'HH:mm')) : DASH

/** Instante com fuso (ex.: expiração de token) → horário local. */
export const formatInstant = (iso: string | null | undefined): string =>
  iso ? safe(() => fnsFormat(new Date(iso), "dd/MM/yyyy 'às' HH:mm")) : DASH

/** Instante com fuso, ou milissegundos → só a hora local, `20:15`. */
export const formatInstantTime = (instant: string | number | null | undefined): string =>
  instant ? safe(() => fnsFormat(new Date(instant), 'HH:mm')) : DASH

/** Minutos inteiros → `7h30`, `8h`, `45min`, `-1h15`. */
export function formatMinutes(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined || !Number.isFinite(minutes)) return DASH
  const rounded = Math.round(minutes)
  const sign = rounded < 0 ? '-' : ''
  const abs = Math.abs(rounded)
  const h = Math.floor(abs / 60)
  const m = abs % 60
  if (h === 0) return `${sign}${m}min`
  return m === 0 ? `${sign}${h}h` : `${sign}${h}h${String(m).padStart(2, '0')}`
}

/** Horas decimais do fio (`"40"`, `"22.50"`) → `40 h`, `22,5 h`. */
export function formatWeeklyHours(value: string | number | null | undefined): string {
  const n = typeof value === 'string' ? (value.trim() === '' ? Number.NaN : Number(value)) : value
  if (n === null || n === undefined || !Number.isFinite(n)) return DASH
  return `${n.toLocaleString(LOCALE, { maximumFractionDigits: 2 })} h`
}

export function formatNumber(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return DASH
  return value.toLocaleString(LOCALE, { maximumFractionDigits: digits, minimumFractionDigits: digits })
}

/** Decimal do fio (`"12.500"`) → `12,5`, sem zeros à direita; `signed` escreve o `+`. */
export function formatDecimal(value: string | number, maxDigits = 3, signed = false): string {
  const n = typeof value === 'string' ? (value.trim() === '' ? Number.NaN : Number(value)) : value
  if (!Number.isFinite(n)) return DASH
  return n.toLocaleString(LOCALE, { maximumFractionDigits: maxDigits, signDisplay: signed ? 'exceptZero' : 'auto' })
}

/** Reais do fio (`"1289.9"`) → `R$ 1.289,90`. */
export function formatCurrency(value: string | number): string {
  const n = typeof value === 'string' && value.trim() === '' ? Number.NaN : Number(value)
  return Number.isFinite(n) ? n.toLocaleString(LOCALE, { style: 'currency', currency: 'BRL' }) : DASH
}

/** Fração → `12,5%`. */
export function formatPercent(fraction: number | null | undefined, digits = 0): string {
  if (fraction === null || fraction === undefined || !Number.isFinite(fraction)) return DASH
  return `${(fraction * 100).toLocaleString(LOCALE, { maximumFractionDigits: digits })}%`
}

/** Pluralização simples: `plural(3, 'funcionário', 'funcionários')` → `3 funcionários`. */
export function plural(n: number, one: string, many: string): string {
  return `${n.toLocaleString(LOCALE)} ${n === 1 ? one : many}`
}
