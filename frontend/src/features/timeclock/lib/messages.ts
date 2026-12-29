import { errorCode, errorMessage } from '@/shared/api/errors'

export interface TimeclockProblem {
  title: string
  /** O que a pessoa faz agora. */
  todo: string
}

const SUPPORT = 'Avise o suporte do Restaurant Hub: tentar de novo não resolve.'

/** Falhas da ida ao relógio, por `code`: o 5xx traz mensagem genérica, e cada caso tem saída diferente. */
const CLOCK_PROBLEMS: Record<string, TimeclockProblem> = {
  time_record_source_unavailable: {
    title: 'O relógio não respondeu',
    todo: 'O RHiD, serviço do relógio, está fora do ar ou demorou demais. Tente de novo em alguns minutos; o que já foi importado continua aqui.',
  },
  time_record_source_credentials_refused: { title: 'O RHiD recusou a conta do restaurante', todo: SUPPORT },
  time_record_source_unexpected_answer: { title: 'Não deu para ler a resposta do relógio', todo: SUPPORT },
  time_record_source_not_configured: {
    title: 'Este relógio não está mais configurado na unidade',
    todo: 'Recarregue a página. Se o relógio ainda estiver em uso, avise o suporte do Restaurant Hub.',
  },
}

export function clockProblem(error: unknown): TimeclockProblem {
  return CLOCK_PROBLEMS[errorCode(error) ?? ''] ?? { title: 'Não foi possível sincronizar', todo: errorMessage(error) }
}

const LINK_MESSAGES: Record<string, string> = {
  clock_person_already_linked: 'Outra pessoa acabou de ligar este cadastro do relógio a um funcionário. A lista foi atualizada; confira.',
  employee_already_linked: 'Este funcionário já está ligado a outra pessoa do relógio. Desfaça aquela ligação antes.',
  clock_person_not_found: 'Esta pessoa ainda não marcou o ponto nesta unidade. Antes da primeira marcação, só o dono faz a ligação.',
  linked_employee_not_found: 'Este funcionário não está mais ativo na unidade. Escolha outro.',
  clock_person_link_not_found: 'Esta ligação já tinha sido desfeita. A lista foi atualizada.',
}

/** Recusa de ligar ou desligar uma pessoa do relógio. */
export function linkErrorMessage(error: unknown): string {
  return LINK_MESSAGES[errorCode(error) ?? ''] ?? errorMessage(error)
}
