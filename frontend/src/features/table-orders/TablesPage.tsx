import { Plus, QrCode, Receipt, UtensilsCrossed } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import type { TableOverview } from '@/shared/api/schema'
import { formatNumber, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { ConnectionNotice } from '@/shared/ui/connection-notice'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { useCurrentUnit } from '@/entities/workspace'
import { tableTitle } from '@/entities/table-orders'
import { tableOrdersApi } from './api'
import { OrderingGate } from './components/OrderingGate'
import { TableCard, type TableAction } from './components/TableCard'
import { TableDialog, type TableTarget } from './components/TableDialog'
import { TillNotice } from './components/TillNotice'
import { useNow, useRefreshTableOrders, useTables } from './hooks'
import { tableOrdersErrorMessage } from './lib/messages'

const GRID = 'grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5'

/** `/u/:unitId/mesas` — as mesas da unidade: quem está ocupada, abrir uma e o cadastro (Stage 11.1). */
export function TablesPage() {
  const { unitId = '' } = useParams()
  return (
    <OrderingGate title="Mesas" permission="operate_ordering">
      <Tables key={unitId} unitId={unitId} />
    </OrderingGate>
  )
}

function Tables({ unitId }: { unitId: string }) {
  const { can } = useSession()
  const { unit } = useCurrentUnit()
  const tables = useTables(unitId)
  const now = useNow()
  const canManage = can('manage_tables')
  const [form, setForm] = useState<TableTarget | null>(null)
  const [asking, setAsking] = useState<{ action: Exclude<TableAction, 'rename'>; table: TableOverview } | null>(null)

  const active = tables.data?.filter((table) => table.active) ?? []
  const inactive = canManage ? (tables.data?.filter((table) => !table.active) ?? []) : []
  const occupied = active.filter((table) => table.open_service).length

  const cards = (list: TableOverview[]) =>
    list.map((table) => (
      <TableCard
        key={table.table_id}
        unitId={unitId}
        table={table}
        now={now}
        canManage={canManage}
        onAction={(action) => (action === 'rename' ? setForm({ table }) : setAsking({ action, table }))}
      />
    ))
  const newTable = (
    <Button onClick={() => setForm({ table: null })}>
      <Plus aria-hidden />
      Nova mesa
    </Button>
  )

  return (
    <Page>
      <PageHeader
        title="Mesas"
        description={unit ? `Atendimento nas mesas da unidade ${unit.name}.` : 'Atendimento nas mesas desta unidade.'}
        actions={
          <>
            <Button asChild variant="outline">
              <Link to={`/u/${unitId}/mesas/caixa`}>
                <Receipt aria-hidden />
                Pedidos para o caixa
              </Link>
            </Button>
            {canManage && tables.data && tables.data.length > 0 && (
              <>
                {active.length > 0 && (
                  <Button asChild variant="outline">
                    <Link to={`/u/${unitId}/mesas/qr-codes`}>
                      <QrCode aria-hidden />
                      Imprimir QR codes
                    </Link>
                  </Button>
                )}
                {newTable}
              </>
            )}
          </>
        }
      />
      <ConnectionNotice polled={tables} what="A lista abaixo é a" />
      <TillNotice unitId={unitId} />

      {tables.failure ? (
        <ErrorState error={tables.failure} onRetry={tables.retry} />
      ) : !tables.data ? (
        <div className={GRID} aria-busy="true" aria-label="Carregando as mesas">
          {Array.from({ length: 10 }, (_, index) => (
            <Skeleton key={index} className="h-36 w-full" />
          ))}
        </div>
      ) : active.length === 0 && inactive.length === 0 ? (
        <EmptyState icon={UtensilsCrossed} title="Nenhuma mesa ainda" action={canManage && newTable}>
          {canManage
            ? 'Crie as mesas do salão com o nome que a equipe já usa. Cada uma ganha um QR code para imprimir.'
            : 'O dono ou o gerente cadastra as mesas desta unidade.'}
        </EmptyState>
      ) : (
        <>
          <p className="text-sm text-muted-foreground" aria-live="polite">
            {formatNumber(occupied)} de {plural(active.length, 'mesa ocupada', 'mesas ocupadas')}
          </p>
          {active.length > 0 && (
            <ul aria-label="Mesas" className={GRID}>
              {cards(active)}
            </ul>
          )}
          {inactive.length > 0 && (
            <section aria-label="Mesas desativadas" className="flex flex-col gap-3">
              <p className="text-sm font-medium text-foreground">Desativadas</p>
              <ul className={GRID}>{cards(inactive)}</ul>
            </section>
          )}
        </>
      )}

      {canManage && (
        <>
          <TableDialog unitId={unitId} target={form} onClose={() => setForm(null)} />
          <DeactivateDialog unitId={unitId} table={asking?.action === 'deactivate' ? asking.table : null} onClose={() => setAsking(null)} />
          <RotateCodeDialog unitId={unitId} table={asking?.action === 'rotate' ? asking.table : null} onClose={() => setAsking(null)} />
        </>
      )}
    </Page>
  )
}

interface AskProps {
  unitId: string
  table: TableOverview | null
  onClose: () => void
}

function DeactivateDialog({ unitId, table, onClose }: AskProps) {
  const refresh = useRefreshTableOrders(unitId)
  if (!table) return null
  const title = tableTitle(table.name)
  async function deactivate(target: TableOverview) {
    try {
      await tableOrdersApi.updateTable(unitId, target.table_id, { active: false })
    } catch (error) {
      void refresh()
      throw new Error(tableOrdersErrorMessage(error), { cause: error })
    }
    toast.success(`${title} desativada.`)
    void refresh()
  }
  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Desativar ${title}?`}
      description="Ela sai da lista de atendimento e o QR code dela para de funcionar. Os atendimentos passados ficam guardados, e dá para reativar quando quiser."
      confirmLabel="Desativar mesa"
      tone="destructive"
      onConfirm={() => deactivate(table)}
    />
  )
}

function RotateCodeDialog({ unitId, table, onClose }: AskProps) {
  const refresh = useRefreshTableOrders(unitId)
  const navigate = useNavigate()
  if (!table) return null
  const title = tableTitle(table.name)
  async function rotate(target: TableOverview) {
    try {
      await tableOrdersApi.rotateCode(unitId, target.table_id)
    } catch (error) {
      throw new Error(tableOrdersErrorMessage(error), { cause: error })
    }
    toast.success(`QR code novo para ${title}.${target.active ? ' Imprima e troque o da mesa.' : ''}`)
    await refresh()
    if (target.active) navigate(`/u/${unitId}/mesas/qr-codes?mesa=${target.table_id}`)
  }
  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Trocar o QR code: ${title}?`}
      description="O QR code impresso que está na mesa para de funcionar na hora. Até você imprimir e colocar o novo, quem ler o antigo não consegue pedir."
      confirmLabel="Trocar QR code"
      tone="destructive"
      onConfirm={() => rotate(table)}
    />
  )
}
