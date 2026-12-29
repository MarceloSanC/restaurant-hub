import { errorCode, errorMessage } from '@/shared/api/errors'

const SETTINGS = 'Configurações › Eyemobile'
const UNEXPECTED = 'O Eyemobile respondeu de um jeito que o sistema não reconhece. Se continuar, avise o suporte do Restaurant Hub.'

/** O que alguém corrige na ligação (409 do backend): tentar de novo não resolve. */
const CONNECTION: Record<string, string> = {
  pos_connection_missing: `As chaves do Eyemobile ainda não foram gravadas. O dono as grava em ${SETTINGS}.`,
  unit_not_linked: `Esta unidade ainda não está ligada a uma loja do Eyemobile. O dono a liga em ${SETTINGS}.`,
  sales_feed_credentials_refused: `O Eyemobile recusou as chaves gravadas. O dono precisa trocá-las em ${SETTINGS}.`,
  sales_feed_shop_not_found: `A loja não está mais na conta do Eyemobile. O dono precisa ligar a unidade a outra loja em ${SETTINGS}.`,
  credential_unreadable: `O servidor não consegue mais ler as chaves gravadas. O dono precisa gravá-las de novo em ${SETTINGS}.`,
}

/** O Eyemobile ou o servidor falhou: o status é 5xx, e a causa só está no `code`. */
const FEED: Record<string, string> = {
  sales_feed_busy: 'O Eyemobile está recebendo pedidos demais. Espere alguns minutos e tente de novo.',
  sales_feed_unavailable: 'O Eyemobile não respondeu. Espere alguns minutos e tente de novo.',
  sales_feed_unexpected_answer: UNEXPECTED,
  sales_feed: UNEXPECTED,
  credential_encryption_not_configured: 'O servidor ainda não está pronto para guardar as chaves do Eyemobile. Avise o suporte do Restaurant Hub.',
}

/** Recusas da venda em português de quem usa. */
const BY_CODE: Record<string, string> = {
  ...CONNECTION,
  ...FEED,
  shop_already_linked: 'Esta loja já está ligada a outra unidade. Desligue-a de lá primeiro.',
  sales_file_too_large: 'O arquivo passa de 2 MB. Divida a venda em arquivos menores, por exemplo um por mês.',
  sales_day_not_found: 'Ninguém importou a venda deste dia.',
}

export function salesErrorMessage(error: unknown): string {
  return BY_CODE[errorCode(error) ?? ''] ?? errorMessage(error)
}

/** Recusa que só se resolve nas chaves ou na loja ligada. */
export const isConnectionProblem = (error: unknown): boolean => (errorCode(error) ?? '') in CONNECTION
/** Recusa com causa conhecida: a sincronização parou antes de gravar qualquer dia. */
export const isPosRefusal = (error: unknown): boolean => (errorCode(error) ?? '') in BY_CODE

/** Para quem só exibe `error.message` (o `ConfirmDialog`). */
export async function withSalesMessage<T>(call: Promise<T>): Promise<T> {
  try {
    return await call
  } catch (error) {
    throw new Error(salesErrorMessage(error), { cause: error })
  }
}
