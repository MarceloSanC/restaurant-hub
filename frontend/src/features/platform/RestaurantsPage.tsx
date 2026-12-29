import { useQuery } from '@tanstack/react-query'
import { Building2, Lock } from 'lucide-react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { platformApi, platformKeys } from './api'
import { ProvisionRestaurantDialog } from './components/ProvisionRestaurantDialog'
import { RestaurantsTable } from './components/RestaurantsTable'

const DESCRIPTION =
  'Cada restaurante é um ambiente isolado. Ao provisionar, o primeiro dono é convidado por e-mail e define a própria senha.'

/** Plataforma → Restaurantes (só `platform_admin`): listar, provisionar, convidar dono e corrigir o e-mail do convite. */
export function RestaurantsPage() {
  const { role } = useSession()
  if (role !== 'platform_admin') {
    return (
      <Page>
        <PageHeader title="Restaurantes" />
        <EmptyState icon={Lock} title="Área restrita à administração da plataforma">
          Provisionar restaurantes e convidar donos é tarefa do admin da plataforma. Seu papel não dá acesso a esta tela.
        </EmptyState>
      </Page>
    )
  }
  return <RestaurantsAdmin />
}

function RestaurantsAdmin() {
  const list = useQuery({ queryKey: platformKeys.restaurants(), queryFn: platformApi.listRestaurants })

  return (
    <Page>
      <PageHeader title="Restaurantes" description={DESCRIPTION} actions={<ProvisionRestaurantDialog />} />
      <Card>
        <CardHeader>
          <CardTitle>Restaurantes da plataforma</CardTitle>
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
            <RestaurantsTable restaurants={list.data} />
          )}
        </CardContent>
      </Card>
    </Page>
  )
}
