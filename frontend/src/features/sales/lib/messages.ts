import { errorCode, errorMessage } from '@/shared/api/errors'

/** Recusas da venda em português de quem usa. */
const BY_CODE: Record<string, string> = {
  sales_file_too_large: 'O arquivo passa de 2 MB. Divida a venda em arquivos menores, por exemplo um por mês.',
  sales_day_not_found: 'Ninguém importou a venda deste dia.',
}

export function salesErrorMessage(error: unknown): string {
  return BY_CODE[errorCode(error) ?? ''] ?? errorMessage(error)
}
