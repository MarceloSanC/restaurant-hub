import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'
import { STORAGE_PREFIX } from '@/shared/lib/storage'
import { platformKeys } from './api'

/**
 * Restaurantes provisionados NESTA SESSÃO do navegador — ponte enquanto o backend não
 * lista restaurantes (lacuna `restaurantList`). Sem isto, no modo live, o id devolvido
 * pelo `POST /restaurants` se perde no toast e não há como convidar outro dono depois.
 *
 * Fica no `sessionStorage` (some ao fechar a aba), por usuário: guarda e-mail de donos,
 * então não vai para o `localStorage` compartilhado nem sobrevive à sessão.
 */
export interface SessionOwner {
  id: string
  email: string
}

export interface SessionRestaurant {
  id: string
  /** `null` = dono convidado por id, sem que o restaurante tenha sido criado nesta sessão. */
  name: string | null
  owners: SessionOwner[]
}

const key = (userId: string) => `${STORAGE_PREFIX}platform-session:${userId}`

function read(userId: string): SessionRestaurant[] {
  try {
    const raw = window.sessionStorage.getItem(key(userId))
    const list = raw === null ? [] : (JSON.parse(raw) as unknown)
    return Array.isArray(list) ? (list as SessionRestaurant[]) : []
  } catch {
    return []
  }
}

function write(userId: string, list: SessionRestaurant[]): void {
  try {
    window.sessionStorage.setItem(key(userId), JSON.stringify(list))
  } catch {
    /* storage indisponível — a lista vale só enquanto a tela estiver aberta */
  }
}

/** Acrescenta o dono ao restaurante (criando a entrada se ela ainda não existe). */
export function withOwner(
  list: SessionRestaurant[],
  restaurant: { id: string; name: string | null },
  owner: SessionOwner,
): SessionRestaurant[] {
  const current = list.find((r) => r.id === restaurant.id)
  const merged: SessionRestaurant = {
    id: restaurant.id,
    name: restaurant.name ?? current?.name ?? null,
    owners: [...(current?.owners ?? []).filter((o) => o.id !== owner.id), owner],
  }
  return [merged, ...list.filter((r) => r.id !== restaurant.id)]
}

export function useSessionRestaurants(userId: string) {
  const queryClient = useQueryClient()
  const { data = [] } = useQuery({
    queryKey: platformKeys.session(userId),
    queryFn: () => read(userId),
    staleTime: Infinity,
  })

  const remember = useCallback(
    (restaurant: { id: string; name: string | null }, owner: SessionOwner) => {
      const next = withOwner(read(userId), restaurant, owner)
      write(userId, next)
      queryClient.setQueryData(platformKeys.session(userId), next)
    },
    [queryClient, userId],
  )

  return { restaurants: data, remember }
}
