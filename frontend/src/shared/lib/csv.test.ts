import { describe, expect, it } from 'vitest'
import { decodeCsv, parseCsv } from './csv'

const cells = (text: string) => parseCsv(text, ';')?.map((row) => row.cells) ?? null
const bytes = (...values: number[]) => new Uint8Array(values).buffer

describe('parseCsv', () => {
  it.each([
    ['a;b\r\nc;d\r\n', [['a', 'b'], ['c', 'd']]],
    ['a;b\nc;d', [['a', 'b'], ['c', 'd']]],
    ['a;b\rc;d', [['a', 'b'], ['c', 'd']]],
    ['a;;', [['a', '', '']]],
    ['"x;y";"diz ""oi"""', [['x;y', 'diz "oi"']]],
    ['5" de pão;b', [['5" de pão', 'b']]],
    ['""', [['']]],
    ['', []],
  ])('%j', (text, expected) => {
    expect(cells(text)).toEqual(expected)
  })

  it('a linha é a do arquivo, mesmo depois de linha em branco e de quebra dentro das aspas', () => {
    const rows = parseCsv('cabeçalho\r\n\r\n"duas\r\nlinhas";x\r\nfim', ';')
    expect(rows?.map((row) => row.line)).toEqual([1, 2, 3, 5])
    expect(rows?.[2]?.cells).toEqual(['duas\r\nlinhas', 'x'])
  })

  it.each(['a;"não fecha\nb;c', '"fechou"e seguiu;b'])('aspas tortas não têm leitura: %j', (text) => {
    expect(parseCsv(text, ';')).toBeNull()
  })
})

describe('decodeCsv', () => {
  it('lê UTF-8, descarta o BOM e cai no Windows-1252 do Excel', () => {
    expect(decodeCsv(bytes(0xef, 0xbb, 0xbf, 0x64, 0xc3, 0xa9))).toBe('dé')
    expect(decodeCsv(bytes(0x64, 0xe9))).toBe('dé')
  })
})
