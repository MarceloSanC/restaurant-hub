import { errorMessage, isApiError } from '@/shared/api/errors'

/**
 * Mensagens acionáveis para os erros de domínio de staff (catálogo A.6). O `detail` do
 * servidor é específico da regra, mas termina no id cru do registro (`…: '<uuid>'`) e
 * não diz o que fazer — aqui cada regra conhecida vira "o que houve + como resolver".
 * Regra desconhecida cai no `detail` do servidor sem o id.
 */
const KNOWN: ReadonlyArray<readonly [fragment: string, message: string]> = [
  [
    'funcionário com login não pode ser removido',
    'Este cadastro tem login vinculado e não pode ser apagado. Desligue em vez de apagar: o registro fica no histórico e o acesso é encerrado.',
  ],
  [
    'citado na escala ou no ponto',
    'Este cadastro está numa escala ou ligado ao relógio de ponto e não pode ser apagado. Desligue em vez de apagar: ele sai das novas escalas e o histórico fica.',
  ],
  ['já tem login vinculado', 'Este funcionário já tem login vinculado. Atualize a página para ver o vínculo.'],
  ['desligado não pode receber login', 'Funcionário desligado não pode receber login. Recontrate antes de criar o acesso.'],
  [
    'e-mail já usado como login',
    'Este e-mail já é o login de outra conta. Use outro e-mail ou, se a conta for deste restaurante, use “Vincular conta existente”.',
  ],
  ['e-mail de login inválido', 'E-mail inválido. Confira o endereço — o formato é nome@restaurante.com.'],
  ['e-mail inválido', 'E-mail inválido. Confira o endereço — o formato é nome@restaurante.com.'],
  [
    'nenhuma conta deste restaurante com o e-mail nesta unidade',
    'Nenhuma conta com este e-mail pode ser vinculada aqui: ela precisa ser deste restaurante e ter acesso a esta unidade. Confira o endereço ou crie um login novo.',
  ],
  [
    'já está vinculada a outro registro da unidade',
    'Esta conta já está vinculada a outro cadastro desta unidade. Desvincule de lá antes ou use outra conta.',
  ],
  ['não tem login vinculado', 'Este cadastro não tem mais login vinculado. Atualize a página para ver o estado atual.'],
  ['vínculo de login do funcionário mudou', 'O login deste cadastro foi alterado por outra pessoa agora há pouco. Atualize a página e tente de novo.'],
  [
    'não está habilitada na unidade',
    'Uma das funções escolhidas não vale nesta unidade. Habilite a função na unidade (tela Funções) ou escolha outra.',
  ],
  [
    'não podem se sobrepor',
    'Este período se sobrepõe a uma indisponibilidade já registrada. Ajuste as datas ou remova a outra antes.',
  ],
  ['início deve anteceder o fim', 'O fim precisa ser depois do início.'],
  ['instantes devem ser ingênuos', 'Data e hora em formato inválido. Preencha de novo o início e o fim.'],
  [
    'não encontrado no registro',
    'Esta indisponibilidade não está mais no cadastro — pode ter sido removida por outra pessoa. Atualize a página.',
  ],
  ['unidade destino diferente da origem', 'Escolha uma unidade diferente da atual.'],
  ['exige ao menos uma função', 'Escolha ao menos uma função.'],
  ['exige ao menos um período', 'Marque ao menos um período ou deixe sem preferência.'],
  ['carga semanal contratada inválida', 'Carga semanal inválida. Informe as horas por semana (ex.: 44 ou 22,5).'],
  [
    'função de trabalho não encontrada',
    'Uma das funções escolhidas não existe mais no catálogo. Atualize a página e escolha de novo.',
  ],
  [
    'funcionário não encontrado',
    'Este funcionário não existe mais nesta unidade — o cadastro pode ter sido apagado. Volte para a equipe e confira.',
  ],
]

/** Tira o id cru do fim do `detail` (`…: '<valor>'`) e capitaliza. */
function withoutRawId(detail: string): string {
  const text = detail.replace(/:\s*'[^']*'$/, '').trim()
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}.`
}

export function employeeErrorMessage(error: unknown): string {
  if (!isApiError(error) || error.type !== 'staff_error' || !error.detail) return errorMessage(error)
  const detail = error.detail
  const known = KNOWN.find(([fragment]) => detail.includes(fragment))
  return known ? known[1] : withoutRawId(detail)
}

/** Copiar para outra unidade: o 403 fala do DESTINO (não visível, inexistente ou de outro restaurante). */
export function copyErrorMessage(error: unknown): string {
  if (isApiError(error) && error.isForbidden) {
    return 'Você não tem acesso à unidade de destino. A cópia exige permissão de equipe nas duas unidades.'
  }
  return employeeErrorMessage(error)
}

/**
 * `POST …/login` com `delivery: "email"` e falha no envio: 500 `internal_error`, mas a
 * conta e o vínculo JÁ foram gravados (A.4). Só o envio falhou.
 */
export function isLoginDeliveryFailure(error: unknown): boolean {
  return isApiError(error) && error.status === 500 && error.type === 'internal_error'
}
