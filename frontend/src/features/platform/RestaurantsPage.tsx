import { useQuery } from '@tanstack/react-query'
import { Building2, Lock } from 'lucide-react'
import { isApiError } from '@/shared/api/errors'
import { PLANNED } from '@/shared/api/planned'
import { PreviewBadge, PreviewNotice } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { platformApi, platformKeys } from './api'
import { ProvisionRestaurantDialog } from './components/ProvisionRestaurantDialog'
import { RestaurantsTable } from './components/RestaurantsTable'
import { SessionRestaurants } from './components/SessionRestaurants'
import { useSessionRestaurants } from './session-restaurants'

const DESCRIPTION =
  'Cada restaurante é um ambiente isolado. Ao provisionar, o primeiro dono é convidado por e-mail e define a própria senha.'

/**
 * Plataforma → Restaurantes (só `platform_admin`). Provisionar e convidar dono são rotas
 * REAIS e funcionam nos dois modos; a listagem e a correção de e-mail são previstas.
 */
export function RestaurantsPage() {
  const { role, userId } = useSession()
  if (role !== 'platform_admin' || !userId) {
    return (
      <Page>
        <PageHeader title="Restaurantes" />
        <EmptyState icon={Lock} title="Área restrita à administração da plataforma">
          Provisionar restaurantes e convidar donos é tarefa do admin da plataforma. Seu papel não dá acesso a esta tela.
        </EmptyState>
      </Page>
    )
  }
  return <RestaurantsAdmin userId={userId} />
}

function RestaurantsAdmin({ userId }: { userId: string }) {
  const session = useSessionRestaurants(userId)
  const list = useQuery({ queryKey: platformKeys.restaurants(), queryFn: platformApi.listRestaurants })
  const listUnavailable = isApiError(list.error) && list.error.isNotAvailable

  return (
    <Page>
      <PageHeader
        title="Restaurantes"
        description={DESCRIPTION}
        actions={<ProvisionRestaurantDialog onProvisioned={session.remember} />}
      />
      <PreviewNotice planned={PLANNED.restaurantList} />

      {listUnavailable ? (
        <SessionRestaurants restaurants={session.restaurants} onInvited={session.remember} />
      ) : (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>Restaurantes da plataforma</CardTitle>
              <PreviewBadge planned={PLANNED.restaurantList} />
            </div>
            <CardDescription>Donos com o estado da conta e a quantidade de unidades de cada restaurante.</CardDescription>
          </CardHeader>
          <CardContent>
            {list.isPending ? (
              <div className="flex flex-col gap-2" aria-busy="true" aria-label="Carregando restaurantes">
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-12 w-full" />
              </div>
            ) : list.isError ? (
              <ErrorState error={list.error} onRetry={() => void list.refetch()} />
            ) : list.data.length === 0 ? (
              <EmptyState icon={Building2} title="Nenhum restaurante ainda">
                Provisione o primeiro restaurante em “Novo restaurante”: o dono recebe o convite por e-mail.
              </EmptyState>
            ) : (
              <RestaurantsTable restaurants={list.data} onInvited={session.remember} />
            )}
          </CardContent>
        </Card>
      )}
    </Page>
  )
}
