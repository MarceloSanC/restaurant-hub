import { apiFetch } from '@/shared/api/client'
import { errorCode, errorMessage, isApiError } from '@/shared/api/errors'
import { READ_TIMEOUT_MS } from '@/shared/api/polled'
import type { ConfirmSignupRequest, ConfirmSignupResponse, SignupAvailability, SignupRequest } from '@/shared/api/schema'

/** Cadastro público (Stage 13.5 do backend), sem credencial. */
export const signupApi = {
  availability: () => apiFetch<SignupAvailability>('/signups/availability', { auth: false, signal: AbortSignal.timeout(READ_TIMEOUT_MS) }),
  /** 202 sem corpo, haja conta com o e-mail ou não. */
  request: (body: SignupRequest) => apiFetch<void>('/signups', { method: 'POST', body, auth: false }),
  /** Cria o restaurante e devolve o link em que o dono define a senha. O token só serve uma vez. */
  confirm: (body: ConfirmSignupRequest) => apiFetch<ConfirmSignupResponse>('/signups/confirmations', { method: 'POST', body, auth: false }),
}

/** Com o cadastro desligado no servidor a rota não existe: é o 404 do framework. */
export const isSignupClosed = (error: unknown) => isApiError(error) && error.status === 404

export function signupErrorMessage(error: unknown): string {
  switch (errorCode(error)) {
    case 'terms_version_outdated':
      return 'Os termos de uso mudaram enquanto você preenchia. Leia a versão atual, aceite e envie de novo.'
    case 'too_many_signups':
      return 'Foram muitas tentativas de cadastro. Espere uma hora e tente de novo.'
    default:
      return errorMessage(error)
  }
}
