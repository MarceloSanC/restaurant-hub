import { MutationCache, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { isApiError } from '@/shared/api/errors'
import { AppearanceProvider, useAppearance } from '@/shared/theme/appearance'
import { TooltipProvider } from '@/shared/ui/controls'
import { Toaster } from '@/shared/ui/misc'
import { SessionProvider } from '@/entities/session'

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

function ThemedToaster() {
  const { resolvedTheme } = useAppearance()
  return <Toaster theme={resolvedTheme} />
}

export function AppProviders({ children }: { children: ReactNode }) {
  const [queryClient] = useState(createQueryClient)
  return (
    <QueryClientProvider client={queryClient}>
      <AppearanceProvider>
        <TooltipProvider delayDuration={300}>
          <SessionProvider>{children}</SessionProvider>
          <ThemedToaster />
        </TooltipProvider>
      </AppearanceProvider>
    </QueryClientProvider>
  )
}
