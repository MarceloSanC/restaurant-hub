function split(text: string): { digits: bigint; places: number } {
  const [whole = '0', decimals = ''] = text.split('.')
  return { digits: BigInt(whole + decimals), places: decimals.length }
}

/**
 * Produto exato de dois decimais do fio, não negativos, arredondado uma vez para `scale` casas; o meio
 * vai para o par, como o `ROUND_HALF_EVEN` do backend. Ponto flutuante erraria na casa que decide.
 */
export function multiplyDecimals(a: string, b: string, scale: number): string {
  const [x, y] = [split(a), split(b)]
  const extra = x.places + y.places - scale
  let value = x.digits * y.digits
  if (extra <= 0) value *= 10n ** BigInt(-extra)
  else {
    const unit = 10n ** BigInt(extra)
    const twice = (value % unit) * 2n
    value /= unit
    if (twice > unit || (twice === unit && value % 2n === 1n)) value += 1n
  }
  const text = value.toString().padStart(scale + 1, '0')
  return scale === 0 ? text : `${text.slice(0, -scale)}.${text.slice(-scale)}`
}
