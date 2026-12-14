import { isApiError } from '@/shared/api/errors'

/**
 * 500 `internal_error` nas rotas de convite (A.3.6/A.3.7): a conta JÁ FOI GRAVADA, só o
 * e-mail não saiu. Repetir a operação daria 409 (ou um segundo restaurante).
 */
export function isInviteNotSent(error: unknown): boolean {
  return isApiError(error) && error.status === 500 && error.type === 'internal_error'
}

export const EMAIL_TAKEN_MESSAGE =
  'Este e-mail já tem conta no sistema. Use outro e-mail — se o convite da pessoa se perdeu, ela recebe um link novo em “Esqueci minha senha”, na tela de login.'
