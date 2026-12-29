import type { Measure, Recipe, SaveRecipeRequest } from '@/shared/api/schema'
import { formatQuantity, parseQuantity } from '@/entities/inventory'

/** Uma linha da ficha na tela: o insumo e o que está digitado no campo dele. */
export interface RecipeLine {
  ingredient_id: string
  name: string
  measure: Measure
  text: string
}

/** Quantidade do fio como se digita (`"0.120"` → `0,12`), sem ponto de milhar, que o campo recusaria. */
const toText = (quantity: string) => String(Number(quantity)).replace('.', ',')

export const toLines = (recipe: Recipe): RecipeLine[] =>
  recipe.items.map(({ ingredient_id, name, measure, quantity }) => ({ ingredient_id, name, measure, text: toText(quantity) }))

const quantityIn = (recipe: Recipe, ingredientId: string) => recipe.items.find((item) => item.ingredient_id === ingredientId)?.quantity

function holds(line: RecipeLine, quantity: string | undefined): boolean {
  const parsed = parseQuantity(line.text, line.measure)
  return quantity !== undefined && parsed.ok && Number(parsed.value) === Number(quantity)
}

/** O que está na tela é o que a ficha diz? A ordem das linhas não importa. */
export const sameAs = (lines: readonly RecipeLine[], recipe: Recipe): boolean =>
  lines.length === recipe.items.length && lines.every((line) => holds(line, quantityIn(recipe, line.ingredient_id)))

/**
 * A ficha que outra pessoa gravou no meio da edição, com o que esta pessoa mudou por cima. Só vale o
 * que ela mudou em relação à ficha que leu (`base`): o resto fica como a outra deixou, senão salvar
 * desfaria a edição alheia sem ninguém ver.
 */
export function mergeLines(base: Recipe, mine: readonly RecipeLine[], theirs: Recipe): RecipeLine[] {
  const untouched = (line: RecipeLine) => holds(line, quantityIn(base, line.ingredient_id))
  const mineById = new Set(mine.map((line) => line.ingredient_id))
  const theirLines = new Map(toLines(theirs).map((line) => [line.ingredient_id, line]))
  const kept = mine.flatMap((line) => (untouched(line) ? (theirLines.get(line.ingredient_id) ?? []) : line))
  const added = [...theirLines.values()].filter(
    ({ ingredient_id }) => !mineById.has(ingredient_id) && quantityIn(base, ingredient_id) === undefined,
  )
  return [...kept, ...added]
}

/** `0,12 kg de Tomate italiano, 0,18 kg de Muçarela`. */
export const describeRecipe = (recipe: Recipe): string =>
  recipe.items.map(({ name, measure, quantity }) => `${formatQuantity(quantity, measure)} de ${name}`).join(', ') || 'sem nenhum insumo'

/** O corpo do `PUT`, ou `null` se alguma quantidade não serve. */
export function toItems(lines: readonly RecipeLine[]): SaveRecipeRequest['items'] | null {
  const items: SaveRecipeRequest['items'] = []
  for (const line of lines) {
    const parsed = parseQuantity(line.text, line.measure)
    if (!parsed.ok) return null
    items.push({ ingredient_id: line.ingredient_id, quantity: parsed.value })
  }
  return items
}
