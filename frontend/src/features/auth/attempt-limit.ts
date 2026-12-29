import type { ApiError } from '@/shared/api/errors'
import { plural } from '@/shared/lib/format'

/** Quanto esperar depois do 429; sem o prazo do servidor, a janela inteira do limite (ADR 0.0.0038 do backend). */
export const waitBeforeRetry = ({ retryAfter }: ApiError): string =>
  retryAfter !== undefined && retryAfter < 60 ? plural(retryAfter, 'segundo', 'segundos') : 'um minuto'
