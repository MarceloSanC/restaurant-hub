import { isApiError } from '@/shared/api/errors'
import type { SalesFileProblem } from '@/shared/api/schema'
import { decodeCsv, parseCsv } from '@/shared/lib/csv'
import { parseIsoDate, type IsoDate } from '@/shared/lib/datetime'
import { fromCents } from '@/shared/lib/money'

/** Espelho de `COLUMNS` do backend: nem uma coluna a mais, nem uma a menos. */
export const COLUMNS = ['dia', 'codigo', 'nome', 'quantidade', 'valor_total'] as const
/** Espelho de `MAX_FILE_BYTES` do backend: acima disso nem se envia. */
export const MAX_FILE_BYTES = 2 * 1024 * 1024

/**
 * O modelo vai só com o cabeçalho: uma linha de exemplo esquecida viraria venda de verdade. O BOM faz o
 * Excel abrir em UTF-8.
 */
export const templateFile = () => new Blob([`\uFEFF${COLUMNS.join(';')}\r\n`], { type: 'text/csv' })

export interface FileDay {
  day: IsoDate
  /** Texto do fio, como o servidor devolve. */
  amount: string
}

/** O arquivo escolhido, já lido: o que se confere é o que se envia, mesmo que o original mude depois. */
export interface SalesFile {
  name: string
  body: Blob
  /** O total de cada dia, só para avisar o que se substitui; `null` = não deu para ler, e o servidor diz por quê. */
  days: FileDay[] | null
  /** O que nem adianta enviar. */
  problem: string | null
}

export async function readSalesFile(file: File): Promise<SalesFile> {
  const bytes = await file.arrayBuffer()
  return {
    name: file.name,
    body: new Blob([bytes], { type: 'text/csv' }),
    days: daysOf(decodeCsv(bytes)),
    problem: problemOf(bytes),
  }
}

function problemOf(bytes: ArrayBuffer): string | null {
  // Todo .xlsx é um ZIP, que começa por "PK".
  const [first, second] = new Uint8Array(bytes.slice(0, 2))
  if (first === 0x50 && second === 0x4b) {
    return 'Este arquivo é uma planilha do Excel. Abra-a, use “Salvar como”, escolha “CSV (separado por ponto e vírgula)” e traga o arquivo novo.'
  }
  if (bytes.byteLength > MAX_FILE_BYTES) return 'O arquivo passa de 2 MB. Divida a venda em arquivos menores, por exemplo um por mês.'
  return null
}

const columnName = (cell: string) =>
  cell.normalize('NFKD').replace(/\p{M}/gu, '').trim().toLowerCase().split(/\s+/).join('_')

/**
 * O total por dia, para mostrar antes de gravar o que vai ser substituído. Não valida o arquivo: quem
 * recusa, com linha e motivo, é o servidor. Uma célula que não se lê aqui basta para não haver prévia.
 */
export function daysOf(text: string): FileDay[] | null {
  const [header, ...rows] = (parseCsv(text, ';') ?? []).filter((row) => row.cells.some((cell) => cell.trim() !== ''))
  const names = header?.cells.map(columnName) ?? []
  const [dayAt, amountAt] = [names.indexOf('dia'), names.indexOf('valor_total')]
  if (dayAt < 0 || amountAt < 0 || rows.length === 0) return null

  const cents = new Map<IsoDate, number>()
  for (const { cells } of rows) {
    const day = readDay(cells[dayAt]?.trim() ?? '')
    const amount = readCents(cells[amountAt]?.trim() ?? '')
    if (day === null || amount === null) return null
    cents.set(day, (cents.get(day) ?? 0) + amount)
  }
  return [...cents].map(([day, total]) => ({ day, amount: fromCents(total) })).sort((a, b) => (a.day < b.day ? -1 : 1))
}

function readDay(cell: string): IsoDate | null {
  const brazilian = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(cell)
  const day = brazilian ? `${brazilian[3]}-${brazilian[2]}-${brazilian[1]}` : cell
  try {
    parseIsoDate(day)
    return day
  } catch {
    return null
  }
}

/** `1.234,50` ou `1234,5`; `1.234` é ambíguo, e o servidor o recusa. */
function readCents(cell: string): number | null {
  if (!/^(?:\d{1,15}|\d{1,3}(?:\.\d{3}){1,4}(?=,))(?:,\d{1,2})?$/.test(cell)) return null
  return Math.round(Number(cell.replaceAll('.', '').replace(',', '.')) * 100)
}

export interface FileRefusal {
  problems: SalesFileProblem[]
  /** Quantos defeitos ao todo; a lista traz só os primeiros. */
  count: number
}

/** Os defeitos do arquivo recusado, ou `null` se o erro é outro. */
export function fileRefusal(error: unknown): FileRefusal | null {
  if (!isApiError(error)) return null
  const body = error.payload as { code?: unknown; problems?: SalesFileProblem[]; problem_count?: number } | null
  if (body?.code !== 'sales_file_rejected' || !Array.isArray(body.problems)) return null
  return { problems: body.problems, count: body.problem_count ?? body.problems.length }
}
