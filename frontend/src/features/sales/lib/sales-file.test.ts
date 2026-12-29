import { describe, expect, it } from 'vitest'
import { ApiError } from '@/shared/api/errors'
import { COLUMNS, daysOf, fileRefusal, MAX_FILE_BYTES, readSalesFile, templateFile } from './sales-file'

const HEADER = COLUMNS.join(';')

describe('daysOf', () => {
  it('soma por dia, em ordem, sem erro de centavo', () => {
    const text = `${HEADER}\r\n02/12/2026;1;A;1;0,10\r\n2026-12-01;1;A;1;1.074,85\r\n02/12/2026;2;"B; com ponto e vírgula";1;0,2\r\n\r\n`
    expect(daysOf(text)).toEqual([
      { day: '2026-12-01', amount: '1074.85' },
      { day: '2026-12-02', amount: '0.30' },
    ])
  })

  it('acha as colunas em qualquer ordem, com acento e maiúscula', () => {
    expect(daysOf('Valor total;DIA\n5;01/12/2026')).toEqual([{ day: '2026-12-01', amount: '5.00' }])
  })

  it.each([
    ['', 'vazio'],
    [HEADER, 'só o cabeçalho'],
    ['a;b\n1;2', 'sem as colunas'],
    [`${HEADER}\n31/02/2026;1;A;1;1`, 'data que não existe'],
    [`${HEADER}\n01/12/2026;1;A;1;1.234`, 'ponto ambíguo'],
    [`${HEADER}\n01/12/2026;1;A;1;R$ 1`, 'moeda na célula'],
    [`${HEADER}\n01/12/2026;1;A`, 'linha curta'],
  ])('sem prévia quando não dá para ler tudo: %j (%s)', (text) => {
    expect(daysOf(text)).toBeNull()
  })
})

describe('readSalesFile', () => {
  it('planilha do Excel e arquivo grande demais nem se enviam', async () => {
    expect((await readSalesFile(new File(['PK\u0003\u0004'], 'venda.xlsx'))).problem).toMatch(/planilha do Excel/)
    expect((await readSalesFile(new File(['x'.repeat(MAX_FILE_BYTES + 1)], 'v.csv'))).problem).toMatch(/2 MB/)
    expect((await readSalesFile(new File([HEADER], 'v.csv'))).problem).toBeNull()
  })

  it('o modelo tem só o cabeçalho, que o próprio leitor entende', async () => {
    expect(await templateFile().text()).toMatch(/^\uFEFF?dia;codigo;nome;quantidade;valor_total\r\n$/)
  })
})

describe('fileRefusal', () => {
  it('só o arquivo recusado com a lista de defeitos', () => {
    const problems = [{ line: 2, column: 'dia', reason: 'x' }]
    const refuse = (payload: unknown) => fileRefusal(new ApiError({ status: 422, type: 'pos_error', payload }))
    expect(refuse({ code: 'sales_file_rejected', problems, problem_count: 70 })).toEqual({ problems, count: 70 })
    expect(refuse({ code: 'invalid_sync_period' })).toBeNull()
    expect(refuse(null)).toBeNull()
    expect(fileRefusal(new Error('x'))).toBeNull()
  })
})
