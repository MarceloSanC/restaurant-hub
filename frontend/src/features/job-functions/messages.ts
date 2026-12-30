import { errorMessage, isApiError } from '@/shared/api/errors'

/**
 * Mensagens acionáveis para os erros de domínio do catálogo de funções. O `detail` do
 * servidor traz o id cru da função (`… em uso por algum funcionário: '<uuid>'`), que não
 * ajuda quem está na tela — aqui cada status conhecido vira "o que houve + como resolver".
 */
export function saveNameErrorMessage(error: unknown): string {
  if (isApiError(error)) {
    if (error.isConflict) return 'Já existe uma função com este nome no restaurante. Escolha outro nome.'
    if (error.isNotFound) return 'Esta função não existe mais — pode ter sido apagada por outra pessoa. Feche e confira a lista.'
  }
  return errorMessage(error)
}

export function deleteErrorMessage(error: unknown): string {
  if (isApiError(error)) {
    if (error.isConflict && error.detail?.includes('pedida em alguma escala')) {
      return 'Esta função é pedida em alguma escala do restaurante — as antigas também contam — e não pode ser apagada. Para uma unidade deixar de usá-la, edite as unidades da função e tire a unidade: as escalas continuam como estão.'
    }
    if (error.isConflict) {
      return 'Esta função ainda está em uso por algum funcionário — os desligados também contam. Troque a função desses funcionários na tela da equipe e apague de novo.'
    }
    if (error.isNotFound) return 'Esta função já tinha sido apagada. Feche e confira a lista.'
  }
  return errorMessage(error)
}

export function enablementErrorMessage(error: unknown): string {
  if (isApiError(error)) {
    if (error.isConflict) {
      return 'Algum funcionário de uma unidade que você removeu ainda tem esta função — os desligados também contam. Troque a função deles antes de restringir as unidades.'
    }
    if (error.isForbidden) {
      return 'Você não pode alterar esta habilitação: ela envolve unidades fora do seu acesso ou "todas as unidades", que só o dono define.'
    }
    if (error.isNotFound) return 'Esta função não existe mais — pode ter sido apagada por outra pessoa.'
  }
  return errorMessage(error)
}
