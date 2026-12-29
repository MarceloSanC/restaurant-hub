import type { Measure } from '@/shared/api/schema'
import { multiplyDecimals } from '@/shared/lib/decimal'
import { formatDecimal } from '@/shared/lib/format'

/** Casas decimais de cada medida, espelho de `Measure.scale` do backend: casa a mais é recusada, não arredondada. */
const SCALE: Record<Measure, number> = { kg: 3, g: 0, l: 3, ml: 0, piece: 2 }
const MAX_QUANTITY = 99_999_999

export const MEASURES: ReadonlyArray<{ value: Measure; label: string }> = [
  { value: 'kg', label: 'Quilo (kg)' },
  { value: 'g', label: 'Grama (g)' },
  { value: 'l', label: 'Litro (L)' },
  { value: 'ml', label: 'Mililitro (ml)' },
  { value: 'piece', label: 'Peça' },
]

/** Sufixo do campo de quantidade. */
export const UNIT_LABEL: Record<Measure, string> = { kg: 'kg', g: 'g', l: 'L', ml: 'ml', piece: 'peças' }

/** `"12.500"` em kg → `12,5 kg`; peça concorda com o número. */
export function formatQuantity(value: string | number, measure: Measure, signed = false): string {
  const amount = Math.abs(Number(value))
  const unit = measure === 'piece' && amount > 0 && amount < 2 ? 'peça' : UNIT_LABEL[measure]
  return `${formatDecimal(value, SCALE[measure], signed)} ${unit}`
}

/** Quantidade do fio como se digita (`"0.120"` → `0,12`), sem ponto de milhar, que o campo recusaria. */
export const toTyped = (quantity: string): string => String(Number(quantity)).replace('.', ',')

/** Soma dois decimais do fio em milésimos inteiros, sem o resíduo do ponto flutuante. */
export function addQuantities(a: string, b: string, sign: 1 | -1 = 1): number {
  return (Math.round(Number(a) * 1000) + sign * Math.round(Number(b) * 1000)) / 1000
}

/** `2` caixas a `20` kg → `"40.000"`, com o arredondamento do servidor (ADR 9.4.0001 §4 do backend). */
export const convertSold = (sold: string, factor: string, measure: Measure): string =>
  multiplyDecimals(sold, factor, SCALE[measure])

/** O decimal do fio cabe num lançamento? O zero que o arredondamento deixa não cabe. */
export const fitsLedger = (value: string): boolean => Number(value) > 0 && Number(value) <= MAX_QUANTITY

export type ParsedQuantity = { ok: true; value: string } | { ok: false; problem: string }

interface NumberLimits {
  scale: number
  max: number
  /** Como dizer que não cabe fração (só quando `scale` é zero). */
  whole?: string
  zeroAllowed?: boolean
}

export function parseQuantity(raw: string, measure: Measure, { zeroAllowed = false } = {}): ParsedQuantity {
  return parseNumber(raw, {
    scale: SCALE[measure],
    max: MAX_QUANTITY,
    whole: `Em ${UNIT_LABEL[measure]} a quantidade é um número inteiro.`,
    zeroAllowed,
  })
}

/** Quanto do insumo vem em uma unidade de venda do fornecedor: até seis casas, em qualquer medida. */
export const parseFactor = (raw: string): ParsedQuantity => parseNumber(raw, { scale: 6, max: 999_999 })

/**
 * O que a pessoa digitou → o texto do fio. Vírgula é decimal; um ponto seguido de três algarismos
 * pode ser milhar (`1.250` peças) ou decimal (`1.250` kg da balança), e a tela pergunta em vez de
 * adivinhar: um palpite errado multiplicaria o saldo por mil.
 */
function parseNumber(raw: string, { scale, max, whole: wholeOnly, zeroAllowed = false }: NumberLimits): ParsedQuantity {
  const text = raw.trim()
  const fail = (problem: string): ParsedQuantity => ({ ok: false, problem })
  if (text === '') return fail('Digite a quantidade.')
  if (text.startsWith('-')) return fail('A quantidade não pode ser negativa.')

  let normalized: string
  if (/^\d+(,\d+)?$/.test(text) || /^\d{1,3}(\.\d{3})+,\d+$/.test(text)) normalized = text.replaceAll('.', '').replace(',', '.')
  else if (/^\d{1,3}\.\d{3}$/.test(text)) {
    const [whole = '', rest = ''] = text.split('.')
    return fail(
      scale === 0
        ? `Escreva sem ponto: ${whole}${rest}.`
        : `Não ficou claro. Escreva ${whole},${rest} para decimal ou ${whole}${rest} para milhar.`,
    )
  } else if (/^\d+\.\d+$/.test(text)) normalized = text
  else return fail('Digite só o número, como 12,5.')

  const [whole = '0', decimals = ''] = normalized.split('.')
  const significant = decimals.replace(/0+$/, '')
  if (significant.length > scale) return fail((scale === 0 && wholeOnly) || `Use até ${scale} casas depois da vírgula.`)
  const value = `${whole.replace(/^0+(?=\d)/, '')}${significant ? `.${significant}` : ''}`
  if (Number(value) > max) return fail(`O máximo é ${formatDecimal(max)}.`)
  if (!zeroAllowed && Number(value) === 0) return fail('A quantidade precisa ser maior que zero.')
  return { ok: true, value }
}
