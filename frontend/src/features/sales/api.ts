import { apiFetch } from '@/shared/api/client'
import type {
  ImportSalesFileResponse,
  PosConnection,
  PosShop,
  SalesDay,
  SalesMonth,
  SavePosCredentialsRequest,
  ShopLink,
  SyncSalesRequest,
  SyncSalesResponse,
} from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'

const salesPath = (unitId: string) => `/units/${encodeURIComponent(unitId)}/sales`

/** Venda por dia da unidade (Stage 10.1 do backend): `manage_sales`. */
export const salesApi = {
  /** `month` é `AAAA-MM`; o dia que não vem na lista não foi importado. */
  month: (unitId: string, month: string) => apiFetch<SalesMonth>(salesPath(unitId), { query: { month } }),
  /** 404 `sales_day_not_found` se ninguém importou o dia. */
  day: (unitId: string, day: IsoDate) => apiFetch<SalesDay>(`${salesPath(unitId)}/days/${encodeURIComponent(day)}`),
  /** O corpo é o próprio CSV; cada dia do arquivo substitui o que havia. Um defeito recusa tudo. */
  importFile: (unitId: string, file: Blob) => apiFetch<ImportSalesFileResponse>(`${salesPath(unitId)}/imports`, { method: 'POST', body: file }),
  /** Busca os dias no Eyemobile, até 7 de uma vez; uma falha não grava dia nenhum. */
  sync: (unitId: string, period: SyncSalesRequest) => apiFetch<SyncSalesResponse>(`${salesPath(unitId)}/syncs`, { method: 'POST', body: period }),
}

const shopPath = (unitId: string) => `/units/${encodeURIComponent(unitId)}/pos-shop`

/** Ligação com o Eyemobile (Stage 10.3 do backend): `manage_pos_connection`, só do dono. */
export const posApi = {
  /** As chaves nunca voltam: só se há chave gravada e desde quando. */
  connection: () => apiFetch<PosConnection>('/pos/connection'),
  saveKeys: (keys: SavePosCredentialsRequest) => apiFetch<void>('/pos/connection/credentials', { method: 'PUT', body: keys }),
  deleteKeys: () => apiFetch<void>('/pos/connection/credentials', { method: 'DELETE' }),
  /** Lê do Eyemobile na hora: é aqui que se descobre se as chaves valem. */
  shops: () => apiFetch<{ shops: PosShop[] }>('/pos/shops').then(({ shops }) => shops),
  link: (unitId: string, shopId: string) => apiFetch<ShopLink>(shopPath(unitId), { method: 'PUT', body: { shop_id: shopId } }),
  unlink: (unitId: string) => apiFetch<void>(shopPath(unitId), { method: 'DELETE' }),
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
