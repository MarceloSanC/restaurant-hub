/** Dinheiro do fio (`"1234.50"`) em centavos inteiros: somar sem o resíduo do ponto flutuante. */
export const toCents = (amount: string): number => Math.round(Number(amount) * 100)

/** O que a pessoa digitou (`1.500,00`, `R$ 12,5`, `1500.00`) → o texto do fio; com vírgula, o ponto é milhar. */
export function parseAmount(raw: string): string {
  const text = raw.replace(/^\s*R\$/i, '').trim()
  return text.includes(',') ? text.replaceAll('.', '').replace(',', '.') : text
}

/** Centavos inteiros → o texto do fio. */
export const fromCents = (cents: number): string => (cents / 100).toFixed(2)
