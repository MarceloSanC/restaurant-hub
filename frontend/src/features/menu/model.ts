import { errorCode, errorMessage } from '@/shared/api/errors'
import type { MenuItem } from '@/shared/api/schema'

export const isOffered = (item: MenuItem) => item.on_menu && item.price !== null

const byName = new Intl.Collator('pt-BR', { numeric: true })
/** A ordem do cardápio: pelo número, com empate por nome. */
const byPosition = (a: MenuItem, b: MenuItem) => a.position - b.position || byName.compare(a.name, b.name)

export interface EditableGroup {
  name: string | null
  items: MenuItem[]
}

/** O que aparece, como o cliente vê (o grupo no lugar do primeiro produto dele), e o que está fora, por nome. */
export function splitMenu(items: readonly MenuItem[]): { offered: EditableGroup[]; hidden: MenuItem[] } {
  const groups = new Map<string | null, MenuItem[]>()
  for (const item of items.filter(isOffered).sort(byPosition)) groups.set(item.group, [...(groups.get(item.group) ?? []), item])
  return {
    offered: [...groups].map(([name, grouped]) => ({ name, items: grouped })),
    hidden: items.filter((item) => !isOffered(item)).sort((a, b) => byName.compare(a.name, b.name)),
  }
}

/** Alguém gravou o cardápio deste produto depois que a tela o leu. */
export const isMenuConflict = (error: unknown) => errorCode(error) === 'menu_item_version_conflict'

export const menuErrorMessage = (error: unknown): string =>
  errorCode(error) === 'product_not_found' ? 'Este produto não foi encontrado. Feche e confira a lista.' : errorMessage(error)
