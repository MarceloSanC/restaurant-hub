/** Dinheiro do fio (`"1234.50"`) em centavos inteiros: somar sem o resíduo do ponto flutuante. */
export const toCents = (amount: string): number => Math.round(Number(amount) * 100)

/** Centavos inteiros → o texto do fio. */
export const fromCents = (cents: number): string => (cents / 100).toFixed(2)
