import { FileUp, Link2, Pencil } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApiError, errorCode, isApiError } from '@/shared/api/errors'
import type { InvoiceItemPreview, InvoicePreview } from '@/shared/api/schema'
import { formatDecimal, formatInstant, formatCurrency, plural } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { BackLink } from '@/shared/ui/back-link'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardFooter } from '@/shared/ui/card'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { formatQuantity, UNIT_LABEL, useRefreshStock } from '@/entities/inventory'
import { useSession } from '@/entities/session'
import { useCurrentUnit } from '@/entities/workspace'
import { stockApi } from './api'
import { LinkItemDialog } from './components/LinkItemDialog'
import { useInvoicePreview } from './hooks'
import { formatTaxId, invoiceRefusal, MAX_INVOICE_BYTES, readInvoiceFile, recipientOf, TOO_LARGE, type InvoiceFile } from './lib/invoice-file'
import { invoiceErrorMessage } from './lib/messages'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/**
 * `/u/:unitId/estoque/notas/nova` — do XML ao estoque (Stages 9.3 e 9.4 do backend): escolher o
 * arquivo, conferir, ligar o que falta e lançar. Até lançar, o servidor não guarda nada da nota.
 */
export function ReceiveInvoicePage() {
  const { unitId = '' } = useParams()
  const { can } = useSession()
  const { unit } = useCurrentUnit()
  const [file, setFile] = useState<InvoiceFile | null>(null)

  return (
    <Page className="max-w-3xl gap-4">
      <PageHeader
        title="Lançar nota de compra"
        eyebrow={<BackLink to={`/u/${unitId}/estoque/notas`}>Notas de compra</BackLink>}
        description={`Do XML da nota direto para o estoque ${unit ? `da unidade ${unit.name}` : 'desta unidade'}.`}
      />
      {!can('manage_stock') ? (
        <ErrorState error={FORBIDDEN} />
      ) : (
        <>
          <FilePicker file={file} onRead={setFile} />
          {file && <Review key={file.id} unitId={unitId} file={file} />}
        </>
      )}
    </Page>
  )
}

function FilePicker({ file, onRead }: { file: InvoiceFile | null; onRead: (file: InvoiceFile | null) => void }) {
  const [problem, setProblem] = useState<string>()

  async function pick(input: HTMLInputElement) {
    const chosen = input.files?.[0]
    if (!chosen) return
    setProblem(undefined)
    onRead(null)
    if (chosen.size > MAX_INVOICE_BYTES) {
      setProblem(TOO_LARGE)
    } else {
      try {
        onRead(await readInvoiceFile(chosen))
      } catch {
        setProblem('Não deu para abrir o arquivo. Escolha de novo.')
      }
    }
  }

  return (
    <Field
      id="invoice-file"
      label={file ? 'Trocar o arquivo' : 'Arquivo XML da nota'}
      description={
        file ? (
          <span className="wrap-anywhere">Conferindo: {file.name}</span>
        ) : (
          'É o arquivo .xml que o fornecedor manda por e-mail com a nota. O PDF (DANFE) não serve.'
        )
      }
      error={problem}
    >
      {(aria) => (
        <Input
          type="file"
          accept=".xml,text/xml,application/xml"
          className="h-11 cursor-pointer py-1.5 file:mr-3 file:h-8 file:cursor-pointer file:rounded-md file:border-0 file:bg-muted file:px-3 file:text-sm file:font-medium file:text-foreground"
          // Sem limpar antes, escolher o mesmo arquivo de novo não dispara nada.
          onClick={(event) => {
            event.currentTarget.value = ''
          }}
          onChange={(event) => void pick(event.currentTarget)}
          {...aria}
        />
      )}
    </Field>
  )
}

function Review({ unitId, file }: { unitId: string; file: InvoiceFile }) {
  const preview = useInvoicePreview(unitId, file)

  if (preview.isPending) {
    return (
      <div className="flex flex-col gap-2" aria-busy="true" aria-label="Lendo a nota">
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-40 w-full" />
      </div>
    )
  }
  if (!preview.data) {
    const { error } = preview
    const refused = isApiError(error) && (error.status === 422 || error.status === 413)
    if (!refused) return <ErrorState error={error} onRetry={() => void preview.refetch()} />
    return (
      <Callout tone="negative" title="Esta nota não pode ser lançada">
        {invoiceRefusal(error, file)}
      </Callout>
    )
  }
  return (
    <>
      {/* A releitura falhou: o que está na tela pode não ter o último item ligado. */}
      {preview.isError && <ErrorState error={preview.error} onRetry={() => void preview.refetch()} />}
      <Conference unitId={unitId} file={file} invoice={preview.data} onReread={() => preview.refetch()} />
    </>
  )
}

interface ConferenceProps {
  unitId: string
  file: InvoiceFile
  invoice: InvoicePreview
  onReread: () => Promise<unknown>
}

function Conference({ unitId, file, invoice, onReread }: ConferenceProps) {
  const navigate = useNavigate()
  const refreshStock = useRefreshStock()
  const [linking, setLinking] = useState<InvoiceItemPreview | null>(null)
  const [receiving, setReceiving] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  const pending = invoice.items.filter((item) => item.pending)
  const ready = invoice.items.filter((item) => !item.pending)
  const list = `/u/${unitId}/estoque/notas`

  async function receive() {
    setReceiving(true)
    setProblem(null)
    try {
      await stockApi.receiveInvoice(unitId, file.body)
      toast.success(`Nota nº ${invoice.number} lançada: ${plural(invoice.items.length, 'item entrou', 'itens entraram')} no estoque.`)
      refreshStock()
      void navigate(list)
    } catch (error) {
      setProblem(invoiceErrorMessage(error))
      // A nota ou uma ligação mudou desde a conferência: a tela mostra como ficou.
      if (isApiError(error) && error.isConflict) await onReread()
      if (errorCode(error) === 'invoice_already_received') {
        setProblem(null)
        refreshStock()
      }
      setReceiving(false)
    }
  }

  return (
    <Card>
      <CardContent className="flex flex-col gap-5 p-4 sm:p-5">
        <InvoiceHeader file={file} invoice={invoice} />
        {invoice.already_received ? (
          <Callout tone="warning" title="Esta nota já deu entrada no estoque">
            Cada nota entra uma vez só no restaurante. Se ela foi lançada errada ou em outra unidade, estorne-a em Notas de compra e lance
            de novo.
          </Callout>
        ) : (
          <>
            {pending.length > 0 && (
              <ItemSection title={`Falta ligar (${pending.length})`} help="Diga a qual insumo cada item corresponde. Na próxima nota deste fornecedor ele já vem ligado.">
                {pending.map((item) => (
                  <ItemRow key={item.item_number} item={item} onLink={() => setLinking(item)} />
                ))}
              </ItemSection>
            )}
            {ready.length > 0 && (
              <ItemSection title={`Prontos (${ready.length})`}>
                {ready.map((item) => (
                  <ItemRow key={item.item_number} item={item} onLink={() => setLinking(item)} />
                ))}
              </ItemSection>
            )}
            <Callout tone="info" title="Nada entra no estoque até você lançar">
              Pode sair quando quiser: os itens que você já ligou ficam guardados, e a nota não. Para continuar depois, escolha o arquivo de
              novo.
            </Callout>
            <FormError message={problem} />
          </>
        )}
      </CardContent>
      <CardFooter className="flex-col-reverse items-stretch sm:flex-row sm:justify-end">
        <Button asChild variant="outline">
          <Link to={list}>{invoice.already_received ? 'Ver notas de compra' : 'Sair sem lançar'}</Link>
        </Button>
        {!invoice.already_received && (
          <Button pending={receiving} disabled={pending.length > 0} onClick={() => void receive()}>
            <FileUp aria-hidden />
            {pending.length > 0 ? `Falta ligar ${plural(pending.length, 'item', 'itens')}` : 'Lançar no estoque'}
          </Button>
        )}
      </CardFooter>
      <LinkItemDialog
        unitId={unitId}
        supplierTaxId={invoice.supplier_tax_id}
        item={linking}
        onClose={() => setLinking(null)}
        onLinked={onReread}
      />
    </Card>
  )
}

function InvoiceHeader({ file, invoice }: { file: InvoiceFile; invoice: InvoicePreview }) {
  const recipient = recipientOf(file)
  return (
    <div className="flex flex-col gap-3">
      <div>
        <h2 className="text-base font-semibold wrap-anywhere">{invoice.supplier_name}</h2>
        <p className="tabular text-sm text-muted-foreground">
          {formatTaxId(invoice.supplier_tax_id)} · nota nº {invoice.number}, série {invoice.series} · emitida em{' '}
          <time dateTime={invoice.issued_at}>{formatInstant(invoice.issued_at)}</time>
        </p>
      </div>
      {recipient && (
        <div className="rounded-md bg-muted px-3 py-2 text-sm">
          <p className="wrap-anywhere">
            Emitida para <strong>{recipient.name}</strong> <span className="tabular">({formatTaxId(recipient.taxId)})</span>
          </p>
          <p className="text-xs text-muted-foreground">Confira se é o seu restaurante: o sistema ainda não tem o seu CNPJ para comparar.</p>
        </div>
      )}
    </div>
  )
}

function ItemSection({ title, help, children }: { title: string; help?: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-2" aria-label={title}>
      <h3 className="text-sm font-semibold">{title}</h3>
      {help && <p className="text-xs text-muted-foreground">{help}</p>}
      <ul className="flex flex-col divide-y divide-border rounded-md border border-border">{children}</ul>
    </section>
  )
}

function ItemRow({ item, onLink }: { item: InvoiceItemPreview; onLink: () => void }) {
  const { ingredient, factor, quantity } = item
  const perUnit = ingredient && factor ? `1 ${item.item_unit} = ${formatDecimal(factor, 6)} ${UNIT_LABEL[ingredient.measure]}` : null
  return (
    <li className="flex flex-col gap-2 p-3 text-sm sm:flex-row sm:items-center">
      <div className="min-w-0 flex-1">
        <p className="font-medium wrap-anywhere">{item.description}</p>
        <p className="tabular text-xs text-muted-foreground">
          {formatDecimal(item.sold_quantity, 4)} {item.item_unit} · {formatCurrency(item.total)}
        </p>
        {ingredient && (
          <p className={cn('mt-1 wrap-anywhere', item.pending && 'text-negative')}>
            {quantity !== null ? (
              <>
                <strong className="tabular">{formatQuantity(quantity, ingredient.measure, true)}</strong> de {ingredient.name}{' '}
                <span className="tabular text-xs text-muted-foreground">({perUnit})</span>
              </>
            ) : (
              `${ingredient.name}: com ${perUnit}, a quantidade não cabe no estoque. Corrija a conversão.`
            )}
          </p>
        )}
      </div>
      <Button
        variant={item.pending ? 'default' : 'outline'}
        size="sm"
        className="h-9 shrink-0"
        aria-label={`${ingredient ? 'Trocar insumo de' : 'Ligar'} ${item.description}`}
        onClick={onLink}
      >
        {ingredient ? <Pencil aria-hidden /> : <Link2 aria-hidden />}
        {ingredient ? 'Trocar' : 'Ligar a um insumo'}
      </Button>
    </li>
  )
}
