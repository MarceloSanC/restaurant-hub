import { apiFetch } from '@/shared/api/client'
import type { ImportSalesFileResponse, SalesDay, SalesMonth } from '@/shared/api/schema'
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
}

export const salesKeys = {
  all: ['sales'] as const,
  month: (unitId: string, month: string) => ['sales', unitId, 'month', month] as const,
  day: (unitId: string, day: IsoDate) => ['sales', unitId, 'day', day] as const,
}
