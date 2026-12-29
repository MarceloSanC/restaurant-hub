import { useMutation } from '@tanstack/react-query'
import { ChevronLeft, Download, FileSpreadsheet } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError } from '@/shared/api/errors'
import type { SalesDayTotal } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import { formatNumber, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { salesApi } from './api'
import { DayChanges, type DayChange } from './components/DayChanges'
import { useRefreshSales, useStoredTotals } from './hooks'
import { salesErrorMessage } from './lib/messages'
import { fileRefusal, readSalesFile, templateFile, type FileRefusal, type SalesFile } from './lib/sales-file'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

const COLUMN_HELP: ReadonlyArray<[name: string, help: string, example: string]> = [
  ['dia', 'o dia do caixa', '05/12/2026'],
  ['codigo', 'o código do produto no caixa', '101'],
  ['nome', 'o nome do produto', 'Café expresso'],
  ['quantidade', 'quanto vendeu, até 3 casas', '27,845'],
  ['valor_total', 'o total cobrado, não o preço', '1.078,20'],
]

/** `/u/:unitId/vendas/importar` — a venda diária por arquivo (Stage 10.1 do backend). */
export function ImportSalesPage() {
  const { unitId = '' } = useParams()
  const { can } = useSession()
  return (
    <Page className="max-w-3xl">
      <PageHeader
        title="Importar vendas"
        eyebrow={
          <Link
            to={`/u/${unitId}/vendas`}
            className="inline-flex min-h-9 w-fit items-center gap-1 rounded-sm text-sm text-muted-foreground underline-offset-4 hover:text-foreground hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
          >
            <ChevronLeft className="size-4" aria-hidden />
            Vendas
          </Link>
        }
        description="Uma linha por produto e por dia. O dia que já tem venda é substituído inteiro."
      />
      {/* Um arquivo por unidade: trocar de unidade no topo não pode levar o arquivo escolhido para a outra. */}
      {can('manage_sales') ? <Importer key={unitId} unitId={unitId} /> : <ErrorState error={FORBIDDEN} />}
    </Page>
  )
}

function downloadTemplate() {
  const url = URL.createObjectURL(templateFile())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = 'modelo-vendas.csv'
  anchor.click()
  URL.revokeObjectURL(url)
}

function Importer({ unitId }: { unitId: string }) {
  const refresh = useRefreshSales()
  const [file, setFile] = useState<SalesFile | null>(null)
  const [unreadable, setUnreadable] = useState(false)
  const send = useMutation({
    mutationFn: async ({ body, stored }: { body: Blob; stored: ReadonlyMap<IsoDate, SalesDayTotal> }) => {
      const { days } = await salesApi.importFile(unitId, body)
      return days.map((day): DayChange => ({ day: day.day, amount: day.amount, replaces: day.replaced, previous: stored.get(day.day) }))
    },
    onSuccess: (days) => toast.success(`Venda de ${plural(days.length, 'dia gravada', 'dias gravada')}.`),
    // Também na falha: se a venda entrou sem a resposta chegar, a tela de Vendas a mostra.
    onSettled: refresh,
  })
  const refusal = fileRefusal(send.error)

  async function choose(chosen: File | undefined) {
    if (!chosen) return
    send.reset()
    setUnreadable(false)
    try {
      setFile(await readSalesFile(chosen))
    } catch {
      setFile(null)
      setUnreadable(true)
    }
  }

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Arquivo de venda</CardTitle>
          <CardDescription>
            Preencha o modelo no Excel e salve como CSV. Formate a coluna codigo como texto, para o Excel não cortar zeros nem dígitos.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <dl className="grid grid-cols-1 gap-x-4 gap-y-1 text-sm sm:grid-cols-[auto_1fr]">
            {COLUMN_HELP.map(([name, help, example]) => (
              <div key={name} className="contents">
                <dt className="font-mono text-xs leading-5 font-medium">{name}</dt>
                <dd className="mb-1 text-muted-foreground sm:mb-0">
                  {help}, como <span className="tabular">{example}</span>
                </dd>
              </div>
            ))}
          </dl>
          <Button variant="outline" className="w-fit" onClick={downloadTemplate}>
            <Download aria-hidden />
            Baixar modelo
          </Button>
          <Field
            id="sales-file"
            label={file ? 'Escolher outro arquivo' : 'Escolher arquivo'}
            error={unreadable ? 'Não deu para ler o arquivo. Feche-o no Excel e escolha de novo.' : undefined}
          >
            {(aria) => (
              <Input
                type="file"
                accept=".csv,text/csv"
                // O texto do navegador diria "nenhum arquivo" depois de limpo; o nome aparece logo abaixo.
                className="h-11 py-2 text-transparent file:mr-3 file:border-0 file:bg-transparent file:font-medium file:text-accent"
                disabled={send.isPending}
                onChange={(event) => {
                  const input = event.target
                  // Limpo, o campo aceita o mesmo arquivo de novo depois de corrigido.
                  void choose(input.files?.[0]).finally(() => (input.value = ''))
                }}
                {...aria}
              />
            )}
          </Field>
          {file && (
            <p className="flex min-w-0 items-center gap-2 text-sm">
              <FileSpreadsheet className="size-4 shrink-0 text-muted-foreground" aria-hidden />
              <span className="truncate font-medium" title={file.name}>
                {file.name}
              </span>
            </p>
          )}
          <FormError message={file?.problem} />
        </CardContent>
      </Card>

      {refusal ? (
        <Refused refusal={refusal} />
      ) : send.isSuccess ? (
        <Imported unitId={unitId} changes={send.data} />
      ) : (
        file &&
        !file.problem && (
          <Review
            unitId={unitId}
            file={file}
            pending={send.isPending}
            error={send.isError ? salesErrorMessage(send.error) : null}
            onImport={(stored) => send.mutate({ body: file.body, stored })}
          />
        )
      )}
    </>
  )
}

interface ReviewProps {
  unitId: string
  file: SalesFile
  pending: boolean
  error: string | null
  onImport: (stored: ReadonlyMap<IsoDate, SalesDayTotal>) => void
}

/** Antes de gravar: o que o arquivo traz em cada dia e o que ele vai substituir. */
function Review({ unitId, file, pending, error, onImport }: ReviewProps) {
  const days = file.days ?? []
  const stored = useStoredTotals(
    unitId,
    days.map((item) => item.day),
  )
  const changes = days.map(({ day, amount }): DayChange => ({ day, amount, replaces: stored.totals.has(day), previous: stored.totals.get(day) }))
  const replaced = changes.filter((change) => change.replaces).length
  // Enquanto envia, a tela não troca o que a pessoa conferiu pela releitura.
  if (stored.status === 'pending' && !pending) {
    return <Skeleton className="h-40 w-full" aria-busy="true" aria-label="Conferindo o que já está gravado" />
  }

  return (
    <section aria-label="Conferência" className="flex flex-col gap-3">
      {file.days === null ? (
        <Callout tone="warning" title="Não deu para prever os dias deste arquivo">
          Se houver algo errado, a importação aponta a linha e nada é gravado. Os dias que já têm venda são substituídos.
        </Callout>
      ) : (
        <>
          {stored.status === 'error' ? (
            <Callout tone="warning" title="Não deu para conferir o que já está gravado">
              Os dias abaixo que já tiverem venda serão substituídos.
            </Callout>
          ) : (
            replaced > 0 && (
              <Callout tone="warning" title={`${plural(replaced, 'dia já tem', 'dias já têm')} venda gravada`}>
                Importar substitui a venda inteira de cada um. Confira o total de agora e o novo.
              </Callout>
            )
          )}
          <DayChanges label="O que será gravado" changes={changes} />
        </>
      )}
      <FormError message={error} />
      <Button className="w-full sm:w-fit" pending={pending} onClick={() => onImport(stored.totals)}>
        {file.days === null
          ? 'Importar arquivo'
          : replaced > 0
            ? `Importar e substituir ${plural(replaced, 'dia', 'dias')}`
            : `Importar ${plural(days.length, 'dia', 'dias')}`}
      </Button>
    </section>
  )
}

function Imported({ unitId, changes }: { unitId: string; changes: DayChange[] }) {
  const month = changes.at(-1)?.day.slice(0, 7)
  return (
    <section aria-label="Resultado" className="flex flex-col gap-3">
      <Callout
        tone="positive"
        title={`Venda de ${plural(changes.length, 'dia', 'dias')} gravada`}
        action={
          <Button asChild variant="outline" size="sm">
            <Link to={`/u/${unitId}/vendas?mes=${month}`}>Ver vendas</Link>
          </Button>
        }
      />
      <DayChanges label="O que foi gravado" changes={changes} done />
    </section>
  )
}

/** Tudo o que há para corrigir na planilha, de uma vez; o servidor não grava parte de um arquivo. */
function Refused({ refusal: { problems, count } }: { refusal: FileRefusal }) {
  return (
    <section aria-label="Problemas do arquivo" className="flex flex-col gap-3">
      <Callout tone="negative" title={`${plural(count, 'problema', 'problemas')} no arquivo. Nada foi gravado.`}>
        Corrija na planilha, salve e escolha o arquivo de novo.
        {count > problems.length && ` Aqui estão os ${formatNumber(problems.length)} primeiros.`}
      </Callout>
      <ol aria-label="Linhas a corrigir" className="flex flex-col divide-y divide-border rounded-lg border border-border bg-card">
        {problems.map(({ line, column, reason }, index) => (
          <li key={index} className="flex flex-col gap-0.5 px-3 py-2.5 text-sm sm:flex-row sm:gap-3">
            <span className="tabular shrink-0 font-medium sm:w-44">
              Linha {line}
              {column && (
                <>
                  , <span className="font-mono text-xs">{column}</span>
                </>
              )}
            </span>
            <span className="text-muted-foreground wrap-anywhere first-letter:uppercase">{reason}</span>
          </li>
        ))}
      </ol>
    </section>
  )
}
