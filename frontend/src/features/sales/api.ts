import { api } from '@/shared/api/routes'
import type { SalesDay, SalesMonth, SavePosCredentialsRequest, SyncSalesRequest } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'

/** Venda por dia da unidade (Stage 10.1 do backend): `manage_sales`. */
export const salesApi = {
  /** `month` é `AAAA-MM`; o dia que não vem na lista não foi importado. */
  month: (unitId: string, month: string) =>
    api.get('/units/{unit_id}/sales', { path: { unit_id: unitId }, query: { month } }) as Promise<SalesMonth>,
  /** 404 `sales_day_not_found` se ninguém importou o dia. */
  day: (unitId: string, day: IsoDate) =>
    api.get('/units/{unit_id}/sales/days/{day}', { path: { unit_id: unitId, day } }) as Promise<SalesDay>,
  /** O corpo é o próprio CSV; cada dia do arquivo substitui o que havia. Um defeito recusa tudo. */
  importFile: (unitId: string, file: Blob) =>
    api.post('/units/{unit_id}/sales/imports', { path: { unit_id: unitId }, body: file }),
  /** Busca os dias no Eyemobile, até 7 de uma vez; uma falha não grava dia nenhum. */
  sync: (unitId: string, period: SyncSalesRequest) =>
    api.post('/units/{unit_id}/sales/syncs', { path: { unit_id: unitId }, body: period }),
}

/** Ligação com o Eyemobile (Stage 10.3 do backend): `manage_pos_connection`, só do dono. */
export const posApi = {
  /** As chaves nunca voltam: só se há chave gravada e desde quando. */
  connection: () => api.get('/pos/connection'),
  saveKeys: (keys: SavePosCredentialsRequest) => api.put('/pos/connection/credentials', { body: keys }),
  deleteKeys: () => api.delete('/pos/connection/credentials'),
  /** Lê do Eyemobile na hora: é aqui que se descobre se as chaves valem. */
  shops: () => api.get('/pos/shops').then(({ shops }) => shops),
  link: (unitId: string, shopId: string) =>
    api.put('/units/{unit_id}/pos-shop', { path: { unit_id: unitId }, body: { shop_id: shopId } }),
  unlink: (unitId: string) => api.delete('/units/{unit_id}/pos-shop', { path: { unit_id: unitId } }),
}

export const posKeys = {
  all: ['pos'] as const,
  connection: ['pos', 'connection'] as const,
  shops: ['pos', 'shops'] as const,
}

export const salesKeys = {
  all: ['sales'] as const,
  month: (unitId: string, month: string) => ['sales', unitId, 'month', month] as const,
  day: (unitId: string, day: IsoDate) => ['sales', unitId, 'day', day] as const,
}
