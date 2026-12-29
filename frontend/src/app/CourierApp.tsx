import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useState } from 'react'
import { CourierRunPage } from '@/features/courier-run'

/**
 * A página do entregador (`/entrega`), montada pelo `main.tsx` no lugar do `App` (ADR 12.2.0001): sem
 * shell, sem sessão e sem roteador, para o celular dele não baixar nada da equipe. O ESLint barra aqui
 * qualquer import de `app/`, `entities/` e outra feature. Sempre no tema claro, que se lê melhor ao sol.
 */
export default function CourierApp() {
  const [queryClient] = useState(() => new QueryClient())
  return (
    <QueryClientProvider client={queryClient}>
      <CourierRunPage />
    </QueryClientProvider>
  )
}
