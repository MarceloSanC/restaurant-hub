/** Dinheiro do fio (`"1234.50"`) em centavos inteiros: somar sem o resíduo do ponto flutuante. */
export const toCents = (amount: string): number => Math.round(Number(amount) * 100)

/** Centavos inteiros → o texto do fio. */
export const fromCents = (cents: number): string => (cents / 100).toFixed(2)

/** O que a pessoa digitou → o texto do fio: `1.500,00` e `1500.00` → `1500.00`; com vírgula, o ponto é separador de milhar. */
export function parseAmount(raw: string): string {
  const text = raw.replace(/^R\$/i, '').trim()
  return text.includes(',') ? text.replaceAll('.', '').replace(',', '.') : text
}
