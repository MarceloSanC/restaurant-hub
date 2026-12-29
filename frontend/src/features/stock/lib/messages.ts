import { errorCode, errorMessage, isApiError } from '@/shared/api/errors'

const GONE = 'Este insumo não existe mais: alguém o apagou. Feche e confira a lista.'

/** Recusas do estoque em português de quem usa; o `detail` do servidor traz ids e nomes internos. */
const BY_CODE: Record<string, string> = {
  ingredient_not_found: GONE,
  duplicate_ingredient_name: 'Já existe um insumo com este nome no restaurante. Use outro nome ou lance no que já existe.',
  ingredient_in_use:
    'Este insumo já tem lançamentos em alguma unidade do restaurante e não pode ser apagado, para o histórico não se perder.',
  entry_already_reversed: 'Este lançamento já foi estornado por outra pessoa. Feche para ver o histórico atualizado.',
  entry_precedes_count: 'Depois deste lançamento houve uma contagem, que já acertou o saldo. Se o saldo está errado, conte de novo.',
  entry_not_reversible: 'Contagem e estorno não se estornam. Conte de novo ou lance de novo.',
  entry_belongs_to_invoice: 'Este lançamento veio de uma nota de compra. Estorne a nota inteira em “Notas de compra”.',
  stock_entry_not_found: 'Este lançamento não foi encontrado. Feche para ver o histórico atualizado.',
}

/** Os produtos que a recusa nomeia; vazio se a ficha mudou entre a recusa e a leitura dela (ADR 9.5.0001). */
function productsUsing(error: unknown): string {
  const { products } = (isApiError(error) ? error.payload : null) as { products?: Array<{ name: string; active: boolean }> }
  const names = (products ?? []).map(({ name, active }) => (active ? name : `${name} (desativado)`))
  return names.length > 0 ? names.join(', ') : 'algum produto'
}

export function stockErrorMessage(error: unknown): string {
  if (errorCode(error) === 'ingredient_in_recipe') {
    return `Este insumo está na ficha técnica de ${productsUsing(error)}. Tire-o da ficha, em Produtos, antes de apagar.`
  }
  return BY_CODE[errorCode(error) ?? ''] ?? errorMessage(error)
}

/**
 * Entrada e perda somam a cada envio. Quando a resposta não chega, o lançamento pode ter sido
 * gravado, e repetir sem olhar o contaria duas vezes. A contagem não corre esse risco.
 */
export function movementErrorMessage(error: unknown): string {
  if (isApiError(error) && (error.type === 'network' || error.status >= 500)) {
    return 'Não deu para confirmar se o lançamento foi gravado. Confira o saldo e o histórico deste insumo antes de repetir.'
  }
  return stockErrorMessage(error)
}
