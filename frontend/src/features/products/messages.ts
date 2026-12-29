import { errorCode, errorMessage } from '@/shared/api/errors'
import type { Product } from '@/shared/api/schema'

/** Alguém gravou o produto depois que esta tela o leu. */
export const isVersionConflict = (error: unknown) => errorCode(error) === 'product_version_conflict'

/** Alguém gravou a ficha técnica depois que esta tela a leu. */
export const isRecipeConflict = (error: unknown) => errorCode(error) === 'recipe_version_conflict'

/** O que mostrar do cadastro quando outra pessoa o mudou: `grupo Pizzas, código 001, desativado`. */
export function describeProduct({ group, pos_code, active }: Product): string {
  return `${group ? `grupo ${group}` : 'sem grupo'}, ${pos_code ? `código ${pos_code}` : 'sem código'}${active ? '' : ', desativado'}`
}

export function productErrorMessage(error: unknown): string {
  switch (errorCode(error)) {
    case 'pos_code_already_used':
      return 'Este código do caixa já é de outro produto, que pode estar desativado. Use outro código ou tire-o do outro produto.'
    case 'product_not_found':
      return 'Este produto não foi encontrado. Feche e confira a lista.'
    case 'ingredient_not_found':
      return 'Um dos insumos foi apagado do cadastro enquanto você editava. Tire-o da ficha e salve de novo.'
    default:
      return errorMessage(error)
  }
}
