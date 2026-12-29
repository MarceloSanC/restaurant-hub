import { ArrowLeft, Printer, QrCode } from 'lucide-react'
import { QRCodeSVG } from 'qrcode.react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import type { DiningTable } from '@/shared/api/schema'
import { branding } from '@/shared/config/branding'
import { isLocalOrigin } from '@/shared/lib/origin'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useCurrentUnit } from '@/entities/workspace'
import { OrderingGate } from './components/OrderingGate'
import { useTables } from './hooks'
import { tableTitle } from './lib/status'
import { tableLink } from './lib/table-link'

/** `/u/:unitId/mesas/qr-codes` — a folha com o QR code de cada mesa ativa; `?mesa=` imprime uma só. */
export function TableCodesPage() {
  const { unitId = '' } = useParams()
  return (
    <OrderingGate title="QR codes das mesas" permission="manage_tables">
      <TableCodes key={unitId} unitId={unitId} />
    </OrderingGate>
  )
}

function TableCodes({ unitId }: { unitId: string }) {
  const { unit } = useCurrentUnit()
  const [params] = useSearchParams()
  const only = params.get('mesa')
  const tables = useTables(unitId)
  const sheet = tables.data?.filter((table) => table.active && (!only || table.table_id === only)) ?? []

  return (
    <Page>
      <div data-print-hide className="flex flex-col gap-6">
        <PageHeader
          title={only && sheet[0] ? `QR code: ${tableTitle(sheet[0].name)}` : 'QR codes das mesas'}
          description="A folha abaixo é o que sai na impressão, em A4. Recorte e deixe um em cada mesa."
          eyebrow={
            <Button asChild variant="link" size="sm">
              <Link to={`/u/${unitId}/mesas`}>
                <ArrowLeft aria-hidden />
                Voltar às mesas
              </Link>
            </Button>
          }
          actions={
            sheet.length > 0 && (
              <>
                {only && (
                  <Button asChild variant="outline">
                    <Link to={`/u/${unitId}/mesas/qr-codes`}>Todas as mesas</Link>
                  </Button>
                )}
                <Button onClick={() => window.print()}>
                  <Printer aria-hidden />
                  Imprimir
                </Button>
              </>
            )
          }
        />
        {isLocalOrigin() && (
          <Callout tone="warning" title="Este endereço só abre neste computador">
            O QR code leva o endereço em que esta página está aberta ({window.location.origin}), e o celular do cliente não chega nele.
            Imprima a partir do endereço publicado do sistema.
          </Callout>
        )}
        <Callout tone="info" title="A página do cliente ainda não está no ar">
          O endereço de cada mesa já é o definitivo, então pode imprimir e testar a leitura. O cliente só consegue pedir pelo celular quando
          essa página for entregue.
        </Callout>
      </div>

      {tables.failure ? (
        <ErrorState error={tables.failure} onRetry={tables.retry} />
      ) : !tables.data ? (
        <PageSkeleton rows={4} />
      ) : sheet.length === 0 ? (
        <EmptyState icon={QrCode} title="Nenhuma mesa para imprimir">
          {only ? 'Esta mesa não está ativa nesta unidade.' : 'Crie ou reative uma mesa para ter o QR code dela.'}
        </EmptyState>
      ) : (
        <ul
          aria-label="Folha de impressão"
          data-print-page="table-codes"
          className="grid grid-cols-1 gap-4 sm:grid-cols-2 print:grid-cols-2 print:gap-0"
        >
          {sheet.map((table) => (
            <CodeLabel key={table.table_id} table={table} unitName={unit?.name ?? null} />
          ))}
        </ul>
      )}
    </Page>
  )
}

function CodeLabel({ table, unitName }: { table: DiningTable; unitName: string | null }) {
  const link = tableLink(table.code)
  const title = tableTitle(table.name)
  return (
    <li className="flex break-inside-avoid flex-col items-center gap-2 rounded-lg border border-dashed border-border bg-card p-6 text-center print:rounded-none">
      <h2 className="text-2xl leading-tight font-semibold wrap-anywhere text-foreground">{title}</h2>
      {/* Preto no branco (o padrão da lib) também no tema escuro: é assim que toda câmera lê. Correção
          de erro Q aguenta um canto manchado, e a margem de 4 módulos é a zona de silêncio da norma. */}
      <QRCodeSVG value={link} level="Q" marginSize={4} title={`QR code: ${title}`} className="h-auto w-full max-w-60" size={240} />
      <p className="text-sm font-medium text-foreground">Aponte a câmera do celular para fazer o pedido</p>
      <p className="text-xs break-all text-muted-foreground">{link}</p>
      <p className="text-xs text-muted-foreground">{unitName ?? branding.appName}</p>
    </li>
  )
}
