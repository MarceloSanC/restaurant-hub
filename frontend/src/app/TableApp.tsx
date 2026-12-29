import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useState } from 'react'
import { TablePage, useTableCode } from '@/features/table-page'

/**
 * A página do cliente na mesa (`/mesa`), montada pelo `main.tsx` no lugar do `App` (ADR 11.2.0001): sem
 * shell, sem sessão e sem roteador, para o celular dele não baixar nada da equipe. O ESLint barra aqui
 * qualquer import de `app/`, de outra feature e de entity que não seja a do pedido. Sempre no tema claro.
 */
export default function TableApp() {
  const code = useTableCode()
  // Outro código é outra mesa: nada do que se leu ou montou na anterior passa para ela.
  return <Visit key={code} code={code} />
}

function Visit({ code }: { code: string | null }) {
  const [queryClient] = useState(() => new QueryClient())
  return (
    <QueryClientProvider client={queryClient}>
      <TablePage code={code} />
    </QueryClientProvider>
  )
}
