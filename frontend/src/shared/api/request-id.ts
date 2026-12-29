import { newId } from '@/shared/lib/utils'
import { errorCode } from './errors'

/** A chave já serviu a outro conteúdo: repetir com ela só daria a mesma recusa. */
const REUSED = new Set(['entry_request_reused', 'order_request_reused', 'delivery_request_reused', 'courier_request_reused'])

/**
 * A chave (`request_id`) de cada envio de uma tela, para repetir sem gravar duas vezes. Falhou, o mesmo
 * conteúdo repete com a mesma chave; outro conteúdo é outro envio. Vive enquanto a tela está aberta:
 * guarde em `useState(createResend)`.
 */
export function createResend() {
  const issued = new Map<string, string>()
  return async <T>(content: unknown, submit: (requestId: string) => Promise<T>): Promise<T> => {
    const key = JSON.stringify(content)
    const requestId = issued.get(key) ?? newId()
    issued.set(key, requestId)
    try {
      const saved = await submit(requestId)
      issued.delete(key)
      return saved
    } catch (error) {
      if (REUSED.has(errorCode(error) ?? '')) issued.delete(key)
      throw error
    }
  }
}
