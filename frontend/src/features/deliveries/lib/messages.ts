import { errorCode, errorMessage, isUnconfirmed } from '@/shared/api/errors'

/** Recusas do módulo em português de quem usa; o `detail` do servidor traz ids e nomes internos. */
const BY_CODE: Record<string, string> = {
  courier_not_found: 'Este entregador não foi encontrado nesta unidade.',
  delivery_not_found: 'Esta entrega não foi encontrada nesta unidade.',
  run_not_found: 'Esta saída não foi encontrada nesta unidade.',
  delivery_not_in_run: 'Esta entrega não está mais nesta saída.',
  inactive_courier: 'Este entregador está desativado. Escolha outro ou reative-o em Entregadores.',
  courier_version_conflict: 'Outra pessoa mudou este cadastro agora há pouco. Confira como ele está e salve de novo.',
  delivery_version_conflict: 'Uma entrega mudou agora há pouco. A tela já mostra como ela está: confira e tente de novo.',
  invalid_delivery_transition: 'Uma entrega mudou agora há pouco. A tela já mostra como ela está: confira e tente de novo.',
  delivery_already_finished: 'Esta entrega já foi encerrada e não pode mais ser corrigida.',
  delivery_in_open_run: 'Uma das entregas já está em outra saída aberta. A lista já está atualizada: confira e tente de novo.',
  customer_data_erased: 'O endereço de uma das entregas já foi apagado pelo prazo de 90 dias. Retire-a da saída.',
  run_version_conflict: 'Outra pessoa mudou esta saída agora há pouco. A tela já mostra como ela está: confira e tente de novo.',
  invalid_run_status: 'Esta saída já mudou de situação. A tela já mostra como ela está.',
  run_already_closed: 'Esta saída já foi encerrada ou cancelada: o link não serve mais.',
  stop_already_settled: 'Esta parada já tinha sido marcada. A tela já mostra como ficou.',
  empty_run: 'Inclua pelo menos uma entrega antes de sair.',
  delivery_request_reused: 'Este envio já tinha criado outra entrega. Confira a lista antes de criar de novo.',
  courier_request_reused: 'Este envio já tinha cadastrado outro entregador. Confira a lista antes de cadastrar de novo.',
  unit_timezone_unavailable: 'A unidade está sem fuso horário válido, e sem ele não há “hoje”. O dono corrige em Configurações › Restaurante e unidades.',
}

export function deliveriesErrorMessage(error: unknown): string {
  return BY_CODE[errorCode(error) ?? ''] ?? errorMessage(error)
}

const DOUBT = {
  delivery: {
    same: 'Não deu para confirmar se a entrega foi criada. Pode tentar de novo aqui: o mesmo envio não cria duas.',
    edited: 'A entrega anterior pode ter sido criada, e esta seria mais uma. Feche e confira a lista antes de enviar.',
  },
  courier: {
    same: 'Não deu para confirmar se o entregador foi cadastrado. Pode tentar de novo aqui: o mesmo envio não cadastra dois.',
    edited: 'O cadastro anterior pode ter sido gravado, e este seria mais um. Feche e confira a lista antes de enviar.',
  },
}

/** Só o envio igual repete a chave. `edited`: o que está na tela já não é o que foi enviado, e mandá-lo criaria mais um. */
export function resendErrorMessage(error: unknown, edited: boolean, what: keyof typeof DOUBT): string {
  return isUnconfirmed(error) ? DOUBT[what][edited ? 'edited' : 'same'] : deliveriesErrorMessage(error)
}

/** A saída não tem chave de envio: repetir uma que talvez tenha gravado faria duas. */
export function createErrorMessage(error: unknown, what: string): string {
  return isUnconfirmed(error)
    ? `Não deu para confirmar se ${what}. Feche e confira a lista antes de enviar de novo.`
    : deliveriesErrorMessage(error)
}

const STALE = new Set([
  'courier_version_conflict',
  'delivery_version_conflict',
  'invalid_delivery_transition',
  'delivery_already_finished',
  'delivery_in_open_run',
  'delivery_not_in_run',
  'run_version_conflict',
  'invalid_run_status',
  'run_already_closed',
  'stop_already_settled',
])

/** Outra pessoa (ou o entregador, pelo link) mudou antes: não é falha, é releitura. */
export const isStale = (error: unknown) => STALE.has(errorCode(error) ?? '')
