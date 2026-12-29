import { useMutation } from '@tanstack/react-query'
import { MoreHorizontal, Pencil, Power, QrCode, RefreshCw } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { errorCode } from '@/shared/api/errors'
import type { TableOverview } from '@/shared/api/schema'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Menu, MenuContent, MenuItem, MenuTrigger } from '@/shared/ui/menu'
import { toast } from '@/shared/ui/misc'
import { tableTitle } from '@/entities/table-orders'
import { tableOrdersApi } from '../api'
import { useRefreshTableOrders } from '../hooks'
import { tableOrdersErrorMessage } from '../lib/messages'
import { elapsedSince } from '../lib/status'

export type TableAction = 'rename' | 'rotate' | 'deactivate'

export function TableCard({
  unitId,
  table,
  now,
  canManage,
  onAction,
}: {
  unitId: string
  table: TableOverview
  now: number
  canManage: boolean
  onAction: (action: TableAction) => void
}) {
  const navigate = useNavigate()
  const refresh = useRefreshTableOrders(unitId)
  const title = tableTitle(table.name)
  const servicePath = (serviceId: string) => `/u/${unitId}/mesas/atendimento/${serviceId}`

  const open = useMutation({
    mutationFn: () => tableOrdersApi.openService(unitId, table.table_id),
    onSuccess: (service) => {
      void refresh()
      navigate(servicePath(service.service_id))
    },
    onError: async (error) => {
      if (errorCode(error) === 'table_already_open' && (await joinOpenService())) return
      toast.error(`${title}: ${tableOrdersErrorMessage(error)}`)
      await refresh()
    },
  })

  /** Outra pessoa abriu a mesa antes: em vez da recusa, leva ao atendimento que já existe. */
  async function joinOpenService(): Promise<boolean> {
    try {
      const tables = await tableOrdersApi.tables(unitId)
      const service = tables.find((t) => t.table_id === table.table_id)?.open_service
      if (!service) return false
      toast.info(`${title} já estava aberta por outra pessoa da equipe. Este é o atendimento dela.`)
      void refresh()
      navigate(servicePath(service.service_id))
      return true
    } catch {
      return false
    }
  }

  const reactivate = useMutation({
    mutationFn: () => tableOrdersApi.updateTable(unitId, table.table_id, { active: true }),
    onSuccess: () => toast.success(`${title} reativada. O QR code dela voltou a valer.`),
    onError: (error) => toast.error(`${title}: ${tableOrdersErrorMessage(error)}`),
    onSettled: refresh,
  })

  const service = table.open_service
  return (
    <li className={cn('flex flex-col gap-3 rounded-lg border border-border bg-card p-4 shadow-xs', service && 'border-accent/50 bg-accent/5')}>
      <div className="flex items-start justify-between gap-2">
        <h2 className="min-w-0 text-lg leading-tight font-semibold wrap-anywhere text-foreground">{title}</h2>
        {canManage && (
          <Menu>
            <MenuTrigger asChild>
              <Button variant="ghost" size="icon" className="-mt-1.5 -mr-1.5 shrink-0" aria-label={`Mais ações: ${title}`}>
                <MoreHorizontal aria-hidden />
              </Button>
            </MenuTrigger>
            <MenuContent>
              <MenuItem onSelect={() => onAction('rename')}>
                <Pencil aria-hidden />
                Renomear
              </MenuItem>
              {table.active && (
                <MenuItem onSelect={() => navigate(`/u/${unitId}/mesas/qr-codes?mesa=${table.table_id}`)}>
                  <QrCode aria-hidden />
                  Imprimir QR code
                </MenuItem>
              )}
              <MenuItem onSelect={() => onAction('rotate')}>
                <RefreshCw aria-hidden />
                Trocar QR code
              </MenuItem>
              {table.active && (
                <MenuItem onSelect={() => onAction('deactivate')} tone="destructive">
                  <Power aria-hidden />
                  Desativar
                </MenuItem>
              )}
            </MenuContent>
          </Menu>
        )}
      </div>
      {!table.active ? (
        <>
          <Badge className="self-start">Desativada</Badge>
          <Button variant="outline" className="mt-auto" pending={reactivate.isPending} aria-label={`Reativar ${title}`} onClick={() => reactivate.mutate()}>
            Reativar
          </Button>
        </>
      ) : service ? (
        <>
          <Badge variant="accent" className="self-start">
            Ocupada {elapsedSince(service.opened_at, now)}
          </Badge>
          <Button asChild className="mt-auto">
            <Link to={servicePath(service.service_id)} aria-label={`Ver atendimento: ${title}`}>
              Ver atendimento
            </Link>
          </Button>
        </>
      ) : (
        <>
          <Badge variant="outline" className="self-start">
            Livre
          </Badge>
          <Button variant="outline" className="mt-auto" pending={open.isPending} aria-label={`Abrir mesa: ${title}`} onClick={() => open.mutate()}>
            Abrir mesa
          </Button>
        </>
      )}
    </li>
  )
}
