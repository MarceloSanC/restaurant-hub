import { QueryClientProvider } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { AppearanceProvider, useAppearance } from '@/shared/theme/appearance'
import { TooltipProvider } from '@/shared/ui/controls'
import { Toaster } from '@/shared/ui/misc'
import { SessionProvider } from '@/entities/session'
import { createQueryClient } from './query-client'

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
