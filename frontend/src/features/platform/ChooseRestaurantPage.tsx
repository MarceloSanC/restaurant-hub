import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowRight, Building2, SearchX, Store } from 'lucide-react'
import { useId, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { isApiError } from '@/shared/api/errors'
import type { PlatformRestaurant } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { toast } from '@/shared/ui/misc'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { useWorkspace } from '@/entities/workspace'
import { platformApi, platformKeys } from './api'

/** Busca sem caixa nem acento: "cantina" acha "Cantina", "sao" acha "São". */
function fold(text: string): string {
  return text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
}

/** Restaurantes cujo nome (ou o de uma unidade) contém a busca. */
function filterRestaurants(restaurants: PlatformRestaurant[], search: string): PlatformRestaurant[] {
  const needle = fold(search.trim())
  if (!needle) return restaurants
  return restaurants.filter((r) => fold(r.name).includes(needle) || r.units.some((u) => fold(u.name).includes(needle)))
}

interface Target {
  restaurant: { id: string; name: string }
  unitId: string | null
}

const targetKey = (target: Target) => `${target.restaurant.id}:${target.unitId ?? ''}`

/**
 * Início do admin da plataforma (issue #13): escolher a unidade de um restaurante e entrar
 * nela como o dono. A sessão de admin fica guardada; a faixa do shell mostra o acesso e o encerra.
 */
export function ChooseRestaurantPage() {
  const navigate = useNavigate()
  const { startImpersonation } = useSession()
  const workspace = useWorkspace()
  const list = useQuery({ queryKey: platformKeys.accessible(), queryFn: platformApi.listAccessible })
  const [search, setSearch] = useState('')
  const visible = useMemo(() => filterRestaurants(list.data ?? [], search), [list.data, search])

  const enter = useMutation({
    mutationFn: (target: Target) => startImpersonation(target.restaurant, workspace.data?.email ?? null),
    onSuccess: (_, target) => navigate(target.unitId ? `/u/${target.unitId}` : '/', { replace: true }),
    // 401: a sessão de admin de origem não está mais viva (backend #282). A porta de auth já
    // a encerrou e o `RequireAuth` leva ao login; o toast explica por quê, já que a tela some.
    onError: (error) => {
      if (isApiError(error) && error.status === 401) {
        toast.error('Sua sessão de admin terminou. Entre de novo para acessar um restaurante.')
      }
    },
  })
  const pendingKey = enter.isPending && enter.variables ? targetKey(enter.variables) : null

  return (
    <Page>
      <PageHeader
        title="Escolher empresa"
        description="Escolha a unidade de um restaurante para entrar como o dono, com acesso a tudo. Enquanto o acesso durar, uma faixa no topo mostra onde você está e permite sair."
        actions={
          <Button variant="outline" asChild>
            <Link to="/plataforma/restaurantes">
              <Building2 aria-hidden />
              Gerenciar restaurantes
            </Link>
          </Button>
        }
      />
      <FormError message={enter.error ? `Não foi possível entrar no restaurante. ${enter.error.message}` : null} />

      {list.isPending ? (
        <div className="flex flex-col gap-3" aria-busy="true" aria-label="Carregando restaurantes">
          <Skeleton className="h-9 w-72" />
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-32 w-full" />
        </div>
      ) : list.isError ? (
        <ErrorState error={list.error} onRetry={() => void list.refetch()} />
      ) : list.data.length === 0 ? (
        <EmptyState
          icon={Building2}
          title="Nenhum restaurante cadastrado"
          action={
            <Button asChild>
              <Link to="/plataforma/restaurantes">Provisionar restaurante</Link>
            </Button>
          }
        >
          Provisione o primeiro restaurante para poder entrar nele.
        </EmptyState>
      ) : (
        <>
          <Field id="restaurant-search" label="Buscar por nome" className="md:w-80">
            {(aria) => (
              <Input
                type="search"
                placeholder="Restaurante ou unidade"
                autoComplete="off"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                {...aria}
              />
            )}
          </Field>
          {visible.length === 0 ? (
            <EmptyState
              icon={SearchX}
              title="Nenhum restaurante encontrado"
              action={
                <Button variant="outline" onClick={() => setSearch('')}>
                  Limpar busca
                </Button>
              }
            >
              Nada com “{search.trim()}”. Confira a grafia ou limpe a busca.
            </EmptyState>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              {visible.map((restaurant) => (
                <RestaurantCard
                  key={restaurant.id}
                  restaurant={restaurant}
                  pendingKey={pendingKey}
                  disabled={enter.isPending}
                  onEnter={(unitId) => enter.mutate({ restaurant: { id: restaurant.id, name: restaurant.name }, unitId })}
                />
              ))}
            </div>
          )}
        </>
      )}
    </Page>
  )
}

function RestaurantCard({
  restaurant,
  pendingKey,
  disabled,
  onEnter,
}: {
  restaurant: PlatformRestaurant
  pendingKey: string | null
  disabled: boolean
  onEnter: (unitId: string | null) => void
}) {
  const titleId = useId()
  const count = restaurant.units.length
  const keyOf = (unitId: string | null) => targetKey({ restaurant, unitId })
  return (
    <Card aria-labelledby={titleId}>
      <CardHeader>
        <CardTitle id={titleId}>{restaurant.name}</CardTitle>
        <CardDescription>{count === 0 ? 'Sem unidades' : count === 1 ? '1 unidade' : `${count} unidades`}</CardDescription>
      </CardHeader>
      <CardContent>
        {count === 0 ? (
          <div className="flex flex-col items-start gap-2 text-sm text-muted-foreground">
            <p>Entre como dono para criar a primeira unidade.</p>
            <Button
              variant="outline"
              size="sm"
              pending={pendingKey === keyOf(null)}
              disabled={disabled}
              aria-label={`Entrar como dono em ${restaurant.name}`}
              onClick={() => onEnter(null)}
            >
              Entrar no restaurante
            </Button>
          </div>
        ) : (
          <ul className="flex flex-col gap-2">
            {restaurant.units.map((unit) => (
              <li key={unit.id}>
                <Button
                  variant="outline"
                  className="h-auto min-h-10 w-full justify-between py-2"
                  pending={pendingKey === keyOf(unit.id)}
                  disabled={disabled}
                  aria-label={`Entrar como dono em ${restaurant.name} — ${unit.name}`}
                  onClick={() => onEnter(unit.id)}
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <Store className="text-muted-foreground" aria-hidden />
                    <span className="truncate">{unit.name}</span>
                  </span>
                  <ArrowRight className="text-muted-foreground" aria-hidden />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}
