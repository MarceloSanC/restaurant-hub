import { QueryClientProvider } from '@tanstack/react-query'
import { useState } from 'react'
import { TablePage, useTableCode } from '@/features/table-page'
import { createQueryClient } from './query-client'

/**
 * A raiz da página do cliente na mesa, no lugar do `App`: sem roteador, sessão, menu nem telas da equipe
 * (ADR 11.2.0001). Quem escolhe entre as duas é `loadRoot`.
 */
export default function TableApp() {
  const code = useTableCode()
  // Outro código é outra mesa: nada do que se leu ou montou na anterior passa para ela.
  return <Visit key={code} code={code} />
}

function Visit({ code }: { code: string | null }) {
  const [queryClient] = useState(createQueryClient)
  return (
    <QueryClientProvider client={queryClient}>
      <TablePage code={code} />
    </QueryClientProvider>
  )
}
