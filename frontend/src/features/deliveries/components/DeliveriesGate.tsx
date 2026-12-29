import type { ReactNode } from 'react'
import { ApiError } from '@/shared/api/errors'
import { Page, PageHeader } from '@/shared/ui/page'
import { ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/** Endereço digitado ou salvo respeita o papel, como o menu; o módulo desligado é barrado na rota. */
export function DeliveriesGate({ title, children }: { title: string; children: ReactNode }) {
  const { can } = useSession()
  if (can('manage_deliveries')) return children
  return (
    <Page>
      <PageHeader title={title} />
      <ErrorState error={FORBIDDEN} />
    </Page>
  )
}
