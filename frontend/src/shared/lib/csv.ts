/** Leitura de CSV e da codificação em que o Excel brasileiro o grava. */

export interface CsvRow {
  /** Linha do arquivo em que o registro começa, a partir de 1. */
  line: number
  cells: string[]
}

/** UTF-8 (com ou sem BOM) ou, se não for, Windows-1252: é o que "Salvar como CSV" do Excel produz. */
export function decodeCsv(bytes: ArrayBuffer): string {
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes)
  } catch {
    return new TextDecoder('windows-1252').decode(bytes)
  }
}

/** As linhas do texto, ou `null` se as aspas não fecham: dali em diante não há linha certa. */
export function parseCsv(text: string, delimiter: string): CsvRow[] | null {
  const rows: CsvRow[] = []
  let line = 1
  let start = 1
  let cells: string[] = []
  let cell = ''
  let state: 'plain' | 'quoted' | 'closed' = 'plain'

  const endCell = () => {
    cells.push(cell)
    cell = ''
    state = 'plain'
  }
  const endRow = () => {
    endCell()
    rows.push({ line: start, cells })
    cells = []
    start = line
  }

  for (let i = 0; i < text.length; i += 1) {
    const char = text[i] as string
    const newline = char === '\n' || char === '\r'
    const crlf = char === '\r' && text[i + 1] === '\n'
    if (newline) line += 1

    if (state === 'quoted') {
      if (char !== '"') cell += char
      else if (text[i + 1] === '"') {
        cell += '"'
        i += 1
      } else state = 'closed'
      if (crlf) {
        cell += '\n'
        i += 1
      }
    } else if (newline) {
      if (crlf) i += 1
      endRow()
    } else if (char === delimiter) endCell()
    else if (state === 'closed') return null
    else if (char === '"' && cell === '') state = 'quoted'
    else cell += char
  }

  // `endCell` muda o estado por dentro; o TypeScript só enxerga o valor da última atribuição daqui.
  if ((state as string) === 'quoted') return null
  if (cell !== '' || cells.length > 0 || (state as string) === 'closed') endRow()
  return rows
}
