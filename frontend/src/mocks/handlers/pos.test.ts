import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { ImportSalesFileResponse, PosConnection, PosShop, SalesDay, SalesMonth, ShopLink, SyncSalesResponse } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { apiFailure, connectStoredSessionAuth } from '@/test/helpers'
import { IDS, installMock, loginAs, type TestAccount } from '@/test/render'

/** pos — venda por dia e ligação com o PDV contra o contrato das Stages 10.1 a 10.3 do backend. */
const HEADER = 'dia;codigo;nome;quantidade;valor_total'
const unit = (id: string) => `/units/${id}`
const send = (text: string, unitId = IDS.centro) =>
  apiFetch<ImportSalesFileResponse>(`${unit(unitId)}/sales/imports`, { method: 'POST', body: new Blob([text], { type: 'text/csv' }) })
const month = (value: string, unitId = IDS.centro) => apiFetch<SalesMonth>(`${unit(unitId)}/sales`, { query: { month: value } })
const day = (value: string) => apiFetch<SalesDay>(`${unit(IDS.centro)}/sales/days/${value}`)
const sync = (first_day: string, last_day: string, unitId = IDS.centro) =>
  apiFetch<SyncSalesResponse>(`${unit(unitId)}/sales/syncs`, { method: 'POST', body: { first_day, last_day } })
const connection = () => apiFetch<PosConnection>('/pos/connection')
const saveKeys = (access_key: string, secret_key = 'segredo') =>
  apiFetch('/pos/connection/credentials', { method: 'PUT', body: { access_key, secret_key } })
const link = (unitId: string, shop_id: string) => apiFetch<ShopLink>(`${unit(unitId)}/pos-shop`, { method: 'PUT', body: { shop_id } })
const code = async (promise: Promise<unknown>) => {
  const { status, payload } = await apiFailure(promise)
  return [status, (payload as { code?: string }).code]
}
const problems = async (text: string) => ((await apiFailure(send(text))).payload as { problems: unknown[] }).problems

beforeEach(() => {
  // Sexta-feira; segunda (07 e 14) a casa não abre.
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-18T15:00:00Z') })
  installMock()
  connectStoredSessionAuth()
})
afterEach(() => {
  vi.useRealTimers()
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('venda por dia', () => {
  it('o arquivo grava os dias; de novo, substitui o dia inteiro', async () => {
    await loginAs('manager')
    const first = await send(`${HEADER}\r\n01/10/2026;101;Pizza;2;99,80\r\n2026-10-02;101;Pizza;1,5;1.074,85\r\n`)
    expect(first.days).toEqual([
      { day: '2026-10-01', replaced: false, product_count: 1, amount: '99.80' },
      { day: '2026-10-02', replaced: false, product_count: 1, amount: '1074.85' },
    ])
    const again = await send(`Dia;Código;NOME;Quantidade;Valor total\n01/10/2026;900;Outro;1;10\n`)
    expect(again.days).toEqual([{ day: '2026-10-01', replaced: true, product_count: 1, amount: '10.00' }])
    expect((await day('2026-10-01')).products).toEqual([{ product_code: '900', product_name: 'Outro', quantity: '1.000', amount: '10.00' }])
    expect(await month('2026-10')).toMatchObject({ month: '2026-10', amount: '1084.85', days: [{ day: '2026-10-01', source: 'file' }, { day: '2026-10-02' }] })
  })

  it('um defeito recusa tudo, com cada linha, coluna e motivo, e nada é gravado', async () => {
    await loginAs('owner')
    const text = [HEADER, '01/10/2026;101;Pizza;2;99,80', '31/02/2026;;;0;1.234', '01/10/2026;101;Pizza;1;1', '01/10/2027;1;A;x;1', '1/10;1;A;1;1'].join('\n')
    expect(await problems(text)).toEqual([
      { line: 3, column: 'dia', reason: 'a data não existe no calendário' },
      { line: 3, column: 'codigo', reason: 'não pode ser vazio' },
      { line: 3, column: 'nome', reason: 'não pode ser vazio' },
      { line: 3, column: 'quantidade', reason: 'precisa ser maior que zero' },
      { line: 3, column: 'valor_total', reason: expect.stringContaining('escreva como 1234,5') },
      { line: 4, column: 'codigo', reason: 'produto repetido no mesmo dia (já está na linha 2)' },
      { line: 5, column: 'dia', reason: 'a data está no futuro' },
      { line: 5, column: 'quantidade', reason: expect.stringContaining('escreva como 1234,5') },
      { line: 6, column: 'dia', reason: 'escreva a data como 31/12/2026' },
    ])
    expect((await month('2026-10')).days).toEqual([])
  })

  it.each([
    ['', /vazio/],
    ['a;b;c', /cabeçalho/],
    [HEADER, /nenhuma linha de venda/],
    [`${HEADER}\n"aberta`, /aspas/],
  ])('arquivo sem venda legível é recusado: %j', async (text, reason) => {
    await loginAs('owner')
    expect(await problems(text)).toEqual([{ line: expect.any(Number), column: null, reason: expect.stringMatching(reason) }])
  })

  it('acima de 2 MB é 413; corpo que não é arquivo, 422', async () => {
    await loginAs('owner')
    expect(await code(send('x'.repeat(2 * 1024 * 1024 + 1)))).toEqual([413, 'sales_file_too_large'])
    expect((await apiFailure(apiFetch(`${unit(IDS.centro)}/sales/imports`, { method: 'POST', body: {} }))).status).toBe(422)
  })

  it('dia sem venda existe com total zero; dia não importado é 404', async () => {
    await loginAs('manager')
    expect(await day('2026-12-14')).toMatchObject({ amount: '0.00', products: [], source: 'sync' })
    expect(await code(day('2026-12-15'))).toEqual([404, 'sales_day_not_found'])
    expect((await apiFailure(day('2026-02-31'))).status).toBe(422)
    expect((await apiFailure(month('2026-13'))).status).toBe(422)
  })
})

describe('sincronização', () => {
  it('substitui os dias do período e mantém a venda por arquivo do dia sem venda no PDV', async () => {
    await loginAs('manager')
    await send(`${HEADER}\n07/12/2026;101;Pizza;1;50,00`)
    const result = await sync('2026-12-07', '2026-12-09')
    expect(result.kept_days).toEqual(['2026-12-07'])
    expect(result.days.map((d) => [d.day, d.replaced])).toEqual([['2026-12-08', true], ['2026-12-09', true]])
    expect(await day('2026-12-07')).toMatchObject({ amount: '50.00', source: 'file' })
  })

  it('período: até 7 dias, em ordem e sem dia futuro', async () => {
    await loginAs('manager')
    expect((await sync('2026-12-12', '2026-12-18')).days).toHaveLength(7)
    for (const [first, last] of [['2026-12-11', '2026-12-18'], ['2026-12-02', '2026-12-01'], ['2026-12-18', '2026-12-19']] as const) {
      expect(await code(sync(first, last))).toEqual([422, 'invalid_sync_period'])
    }
    expect((await apiFailure(sync('ontem', 'hoje'))).status).toBe(422)
  })

  it('sem loja ligada ou sem chaves, 409 com o código', async () => {
    await loginAs('owner')
    expect(await code(sync('2026-12-01', '2026-12-01', IDS.shopping))).toEqual([409, 'unit_not_linked'])
    await apiFetch('/pos/connection/credentials', { method: 'DELETE' })
    expect(await code(sync('2026-12-01', '2026-12-01'))).toEqual([409, 'pos_connection_missing'])
  })
})

describe('ligação com o Eyemobile', () => {
  it('a chave gravada nunca volta; apagar mantém as lojas ligadas', async () => {
    await loginAs('owner')
    await saveKeys(' chave-nova ')
    const saved = await connection()
    expect(saved).toEqual({ connected: true, saved_at: '2026-12-18T15:00:00.000Z', links: [expect.objectContaining({ unit_id: IDS.centro, shop_id: 'loja-1' })] })
    expect(JSON.stringify(saved)).not.toContain('chave-nova')
    await apiFetch('/pos/connection/credentials', { method: 'DELETE' })
    expect(await connection()).toMatchObject({ connected: false, saved_at: null, links: [{ shop_id: 'loja-1' }] })
    expect(await code(apiFetch('/pos/shops'))).toEqual([409, 'pos_connection_missing'])
    expect(await code(saveKeys(' '))).toEqual([422, 'invalid_pos_credentials'])
    expect(await code(saveKeys('com espaço'))).toEqual([422, 'invalid_pos_credentials'])
  })

  it('uma loja por unidade, nos dois sentidos', async () => {
    await loginAs('owner')
    expect((await apiFetch<{ shops: PosShop[] }>('/pos/shops')).shops).toHaveLength(3)
    expect(await code(link(IDS.shopping, 'loja-1'))).toEqual([409, 'shop_already_linked'])
    expect(await code(link(IDS.shopping, 'loja-9'))).toEqual([409, 'sales_feed_shop_not_found'])
    expect(await link(IDS.shopping, 'loja-2')).toMatchObject({ unit_id: IDS.shopping, shop_name: 'Bella Vista Shopping Norte' })
    await apiFetch(`${unit(IDS.centro)}/pos-shop`, { method: 'DELETE' })
    expect((await connection()).links.map((l) => l.unit_id)).toEqual([IDS.shopping])
  })
})

describe('quem alcança', () => {
  it.each<TestAccount>(['admin', 'hr', 'employee'])('%s não vê venda nem ligação', async (account) => {
    await loginAs(account)
    for (const call of [month('2026-12'), day('2026-12-01'), sync('2026-12-01', '2026-12-01'), send(HEADER), connection()]) {
      expect((await apiFailure(call)).status).toBe(403)
    }
  })

  it('o gerente vê só a venda das unidades dele, e nada da ligação', async () => {
    await loginAs('manager')
    expect((await apiFailure(month('2026-12', IDS.shopping))).status).toBe(403)
    for (const call of [connection(), saveKeys('a'), apiFetch('/pos/shops'), link(IDS.centro, 'loja-1')]) {
      expect((await apiFailure(call)).status).toBe(403)
    }
  })
})
