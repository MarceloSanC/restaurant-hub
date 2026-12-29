import { errorCode, errorMessage, isApiError } from '@/shared/api/errors'
import type { Product, SkippedPosProduct } from '@/shared/api/schema'

/** Alguém gravou o produto depois que esta tela o leu. */
export const isVersionConflict = (error: unknown) => errorCode(error) === 'product_version_conflict'

/** Alguém gravou a ficha técnica depois que esta tela a leu. */
export const isRecipeConflict = (error: unknown) => errorCode(error) === 'recipe_version_conflict'

/** O que mostrar do cadastro quando outra pessoa o mudou: `grupo Pizzas, código 001, desativado`. */
export function describeProduct({ group, pos_code, active }: Product): string {
  return `${group ? `grupo ${group}` : 'sem grupo'}, ${pos_code ? `código ${pos_code}` : 'sem código'}${active ? '' : ', desativado'}`
}

/** O Eyemobile não entregou a lista porque falta algo na ligação: tentar de novo não resolve. */
export const isPosNotReady = (error: unknown) => errorCode(error) === 'pos_not_ready'

const SKIPPED: Record<SkippedPosProduct['reason'], (product: string) => string> = {
  already_linked: (product) => `já estava ligado a ${product}.`,
  code_taken: (product) => `o código já é de ${product}, que ficou como estava.`,
  product_has_code: (product) => `${product} já tem outro código, que ficou como estava.`,
  product_not_found: () => 'o produto escolhido não está mais no cadastro.',
  changed: (product) => `${product} mudou enquanto você conferia. Confira de novo.`,
}

/** Por que um produto do Eyemobile ficou de fora. */
export const skippedReason = ({ reason, product }: SkippedPosProduct) =>
  SKIPPED[reason](product ? `“${product.name}”${product.active ? '' : ' (desativado)'}` : 'o produto escolhido')

export function productErrorMessage(error: unknown): string {
  switch (errorCode(error)) {
    case 'pos_code_already_used':
      return 'Este código do caixa já é de outro produto, que pode estar desativado. Use outro código ou tire-o do outro produto.'
    case 'product_not_found':
      return 'Este produto não foi encontrado. Feche e confira a lista.'
    case 'ingredient_not_found':
      return 'Um dos insumos foi apagado do cadastro enquanto você editava. Tire-o da ficha e salve de novo.'
    case 'pos_unavailable':
      // O `detail` diz a causa: fora do ar, pedidos demais ou servidor sem a chave de cifragem.
      return `Não deu para ler o Eyemobile agora: ${(isApiError(error) && error.detail) || 'ele não respondeu'}. Tente de novo em alguns minutos.`
    case 'pos_unexpected_answer':
      return 'O Eyemobile respondeu de um jeito que o sistema não reconhece. Se continuar, avise o suporte do Restaurant Hub.'
    default:
      return errorMessage(error)
  }
}
