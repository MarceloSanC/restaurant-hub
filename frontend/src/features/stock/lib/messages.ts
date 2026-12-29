import { errorCode, errorMessage, isApiError, isUnconfirmed } from '@/shared/api/errors'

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
  entry_belongs_to_sales_day: 'Este lançamento veio da venda de um dia. Corrija a venda ou a ficha técnica e refaça a baixa do dia.',
  sales_day_not_imported: 'A venda deste dia não está mais importada. Atualize a página.',
  unit_timezone_unavailable: 'O fuso horário desta unidade não é válido. O dono o corrige em Configurações › Restaurante e unidades.',
  invalid_conversion_factor: 'Confira quanto vem em cada unidade da nota: precisa ser maior que zero e ter até seis casas depois da vírgula.',
  invoice_already_received: 'Esta nota já deu entrada no estoque do restaurante, e cada nota entra uma vez só.',
  invoice_items_pending: 'Alguém mudou uma ligação desta nota enquanto você conferia. Ligue o item que ficou pendente e lance de novo.',
  invoice_not_found: 'Esta nota não foi encontrada. Atualize a página e confira a lista.',
  invoice_already_reversed: 'Esta nota já foi estornada por outra pessoa. Feche para ver a lista atualizada.',
  invoice_precedes_count:
    'Depois desta nota houve contagem de algum item dela, que já acertou o saldo. Se outro item está errado, conte-o também.',
  entry_request_reused: 'Este envio já tinha gravado outro lançamento. Confira o histórico deste insumo antes de lançar de novo.',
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

/** Nota e estorno dela não se repetem: o servidor recusa o segundo, então tentar de novo é seguro. */
export function invoiceErrorMessage(error: unknown): string {
  if (isUnconfirmed(error)) return 'Não deu para confirmar se foi gravado. Pode tentar de novo: a mesma nota não conta duas vezes.'
  return stockErrorMessage(error)
}

/** Baixar o dia de novo dá no mesmo: tentar outra vez é seguro. */
export function depletionErrorMessage(error: unknown): string {
  if (isUnconfirmed(error)) return 'Não deu para confirmar se a baixa foi gravada. Pode tentar de novo: o mesmo dia não baixa duas vezes.'
  if (errorCode(error) === 'invalid_quantity') {
    return 'A venda deste dia gastaria de algum insumo mais do que cabe em um lançamento. Confira a quantidade na ficha técnica e na venda.'
  }
  return stockErrorMessage(error)
}

/** O estorno não tem chave de envio: na dúvida, quem diz se ele entrou é o histórico. */
export function reversalErrorMessage(error: unknown): string {
  if (isUnconfirmed(error)) {
    return 'Não deu para confirmar se o lançamento foi gravado. Confira o saldo e o histórico deste insumo antes de repetir.'
  }
  return stockErrorMessage(error)
}

/**
 * Entrada e perda somam a cada envio, e só o envio igual repete a chave. `edited`: o que está na tela já
 * não é o que foi enviado, e mandá-lo soma ao que talvez tenha sido gravado.
 */
export function movementErrorMessage(error: unknown, edited: boolean): string {
  if (isUnconfirmed(error)) {
    return edited
      ? 'O lançamento anterior pode ter sido gravado, e este soma a ele. Confira o saldo antes de enviar.'
      : 'Não deu para confirmar se o lançamento foi gravado. Pode tentar de novo aqui: o mesmo envio não conta duas vezes.'
  }
  return stockErrorMessage(error)
}
