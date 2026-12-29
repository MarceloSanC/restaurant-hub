import { MutationCache, QueryClient } from '@tanstack/react-query'
import { isApiError } from '@/shared/api/errors'

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        // Não repete erro de autorização, de contrato ou de rota prevista — só falha transitória.
        retry: (count, error) =>
          count < 1 && (!isApiError(error) || ((error.status === 0 || error.status >= 500) && !error.isNotAvailable)),
      },
      mutations: { retry: false },
    },
    mutationCache: new MutationCache(),
  })
}
