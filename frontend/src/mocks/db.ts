import type {
  AccountStatus,
  CourierStop,
  Courier,
  Delivery,
  DeliveryRun,
  Employee,
  Measure,
  OperationalCalendar,
  OrderStatus,
  Product,
  Role,
  RunStop,
  SalesSource,
  ScheduleSummary,
  SchedulingSettings,
  ShopLink,
  StockEntryKind,
  TableService,
  TillOrder,
  TillTask,
  TimeclockSettings,
  TimeRange,
} from '@/shared/api/schema'
import type { IsoDate, NaiveDateTime } from '@/shared/lib/datetime'
import { readJson, removeKey, STORAGE_PREFIX, writeJson } from '@/shared/lib/storage'

/**
 * Banco em memória do mock. Persistido no localStorage para a demo sobreviver ao
 * recarregar (as mudanças feitas na interface continuam lá); "Restaurar dados de
 * demonstração" (Configurações → Sistema) recria a semente.
 */
export interface MockRestaurant {
  id: string
  name: string
}

export interface MockUnit {
  id: string
  restaurant_id: string
  name: string
  timezone: string
}

export interface MockUser {
  id: string
  email: string
  /** Opcional como no backend (ADR 0.0.0039). */
  name?: string | null
  role: Role
  tenant_id: string | null
  unit_ids: string[]
  /** `null` = conta pendente (hash inutilizável no backend real). */
  password: string | null
  status: AccountStatus
}

export interface MockSession {
  sid: string
  user_id: string
  refresh_token: string
  refresh_expires_at: string
  revoked: boolean
  /** Sessão de acesso do admin (issue #13): o restaurante em que ele age como dono. */
  impersonated_tenant_id?: string
}

export interface MockSetupToken {
  token: string
  user_id: string
  purpose: 'invitation' | 'password_reset'
  expires_at: string
  used: boolean
}

export interface MockJobFunction {
  id: string
  tenant_id: string
  name: string
  /** Stage 3.11 (prevista): `true` = vale em todas as unidades. */
  all_units: boolean
  unit_ids: string[]
}

export interface MockAssignment {
  assignment_id: string
  employee_id: string
  counts_toward_workload: boolean
  break_minutes: number | null
  function_exception: boolean
}

export interface MockDemand {
  demand_id: string
  job_function_id: string
  quantity: number
  assignments: MockAssignment[]
}

export interface MockBand {
  band_id: string
  operational_day: IsoDate
  time_range: TimeRange
  demands: MockDemand[]
}

export interface MockScheduleChange {
  version: number
  author_id: string
  at: string
  operations: number
  accepted_warnings: number
}

/** O resumo do fio não traz o tenant; o mock o guarda para isolar as escalas. */
export type MockScheduleSummary = ScheduleSummary & { tenant_id: string }

export interface MockSchedule {
  summary: MockScheduleSummary
  /** Calendário fotografado na criação (a escala mantém o calendário em que nasceu). */
  calendar: OperationalCalendar
  bands: MockBand[]
  changes: MockScheduleChange[]
}

/** Relógio de uma unidade. No backend é configuração do servidor; os instantes são da leitura. */
export interface MockClock {
  source_id: string
  unit_id: string
  name: string
  last_sync_at: string | null
  covered_until: string | null
}

/**
 * Pessoa cadastrada no relógio. `punches_as` diz de que funcionário a demonstração copia as batidas
 * dela; nenhuma rota conta isso, porque ligar uma ponta à outra é trabalho de gente.
 */
export interface MockClockPerson {
  person_ref: string
  source_id: string
  name: string
  registration: string | null
  punches_as: string | null
}

export interface MockClockLink {
  unit_id: string
  person_ref: string
  employee_id: string
}

/** Uma batida: o relógio não diz se é entrada ou saída. */
export interface MockPunch {
  source_id: string
  person_ref: string
  at: NaiveDateTime
}

export type MockProduct = Product & { tenant_id: string }

export interface MockIngredient {
  id: string
  tenant_id: string
  name: string
  measure: Measure
}

/** Quantidades em milésimos inteiros (a maior escala do backend é três casas): soma exata. */
export interface MockStockEntry {
  unit_id: string
  ingredient_id: string
  number: number
  kind: StockEntryKind
  delta: number
  balance_after: number
  recorded_by: string
  recorded_at: string
  note: string | null
  reverses: number | null
  /** A chave do envio da entrada ou da perda; não sai em resposta nenhuma. */
  request_key?: string
  /** Ausente no banco salvo pelo navegador antes da nota de compra existir. */
  invoice_id?: string | null
  /** O dia vendido, só na baixa (`sale`). Ausente no banco salvo antes da baixa existir. */
  sales_day?: IsoDate | null
}

/** O registro de que o dia foi baixado; o que saiu está no livro. */
export interface MockSalesDepletion {
  unit_id: string
  day: IsoDate
  first_at: string
  depleted_by: string
  depleted_at: string
}

/** Ponto de reposição, em milésimos. */
export interface MockReorderPoint {
  unit_id: string
  ingredient_id: string
  quantity: number
}

/** Quantidades em milésimos, por porção vendida. */
export interface MockRecipe {
  product_id: string
  items: Array<{ ingredient_id: string; quantity: number }>
  version: number
}

export interface MockInvoice {
  id: string
  tenant_id: string
  unit_id: string
  access_key: string
  supplier_tax_id: string
  supplier_name: string
  issued_at: string
  received_by: string
  received_at: string
  reversed_by: string | null
  reversed_at: string | null
  /** Ausente nas demos guardadas antes da issue #445. */
  not_stock_items?: MockNotStockItem[]
}

export interface MockNotStockItem {
  item_number: number
  item_code: string
  description: string
  item_unit: string
  sold_quantity: string
  total: string
}

/** Sem insumo e sem fator, é a marca "não é estoque" (issue #445). */
export interface MockSupplierItemLink {
  unit_id: string
  supplier_tax_id: string
  item_code: string
  item_unit: string
  ingredient_id: string | null
  factor: string | null
}

/** Cardápio de um produto (Stage 11.3): preço em centavos; `null` = ainda sem preço, fora do cardápio. */
export interface MockMenuItem {
  product_id: string
  price: number | null
  description: string | null
  position: number
  on_menu: boolean
  /** Ausente no banco salvo pelo navegador antes da edição do cardápio existir. */
  version?: number
}

/** Módulos ligados (Stage 13.6); restaurante sem linha aqui nunca gravou a escolha. */
export interface MockModuleSettings {
  tenant_id: string
  modules: Record<string, boolean>
  version: number
}

export interface MockDiningTable {
  table_id: string
  unit_id: string
  name: string
  code: string
  active: boolean
}

export type MockTableService = TableService & { unit_id: string }

/** Preço em centavos inteiros: soma exata. */
export interface MockTableOrder {
  order_id: string
  unit_id: string
  service_id: string
  table_id: string
  author_id: string | null
  /** A chave do envio, do cliente ou da equipe; não sai em resposta nenhuma. */
  request_key?: string
  items: Array<{ product_id: string; name: string; unit_price: number; quantity: number; note: string | null }>
  placed_at: string
  status: OrderStatus
  status_changed_by: string | null
  status_changed_at: string | null
  version: number
}

/** O envio de um pedido ao caixa. `left_out` são as posições dos itens que não foram, a partir de 1. */
export interface MockTillSubmission {
  order_id: string
  unit_id: string
  state: TillOrder['state']
  due_at: string | null
  attempts: number
  problem: TillOrder['problem']
  left_out: number[]
  till_order_id: string | null
  settled_task: TillTask | null
  version: number
}

/** Módulos ligados (Stage 13.6); restaurante sem linha aqui nunca gravou a escolha. */
export interface MockModuleSettings {
  tenant_id: string
  modules: Record<string, boolean>
  version: number
}

/** As datas gravadas (ADR 13.1.0001 do backend): o estado é calculado. Restaurante sem linha está em teste sem prazo. */
export interface MockSubscription {
  tenant_id: string
  trial_ends_on: IsoDate | null
  paid_through: IsoDate | null
  billing_day: number | null
  cancelled_on: IsoDate | null
}

/** O que no backend é configuração do servidor. */
export interface MockBilling {
  unit_price: string | null
  blocks_writes: boolean
  /** Há provedor de pagamento configurado. */
  online_payment: boolean
  /** Cadastro público ligado, e a versão dos termos em vigor. */
  signup_enabled: boolean
  terms_version: string
}

/** Cadastro público à espera da confirmação do e-mail (Stage 13.5). */
export interface MockSignup {
  token: string
  restaurant_name: string
  /** Ausente nas demos guardadas antes da issue #450. */
  owner_name?: string
  email: string
}

/** Um dia de venda gravado; valor em centavos inteiros, quantidade em texto do fio. */
export interface MockSalesDay {
  unit_id: string
  day: IsoDate
  source: SalesSource
  imported_by: string | null
  imported_at: string
  products: Array<{ product_code: string; product_name: string; quantity: string; amount: number }>
}

/** Chaves do PDV gravadas: só a data. A chave em si não fica nem no mock. */
export interface MockPosConnection {
  tenant_id: string
  saved_at: string
}

export type MockShopLink = ShopLink & { tenant_id: string }

/** A saída que o link do entregador abre (Stage 12.4), com as paradas na ordem. */
export interface MockCourierRun {
  token: string
  status: 'planned' | 'en_route' | 'finished' | 'cancelled'
  stops: CourierStop[]
}

/** `request_key` é a chave do envio que o criou, e não sai em resposta nenhuma. */
export type MockCourier = Courier & { unit_id: string; request_key?: string }

/** Valor em centavos inteiros: soma exata. */
export type MockDelivery = Omit<Delivery, 'amount_due'> & { unit_id: string; amount_due: number; request_key?: string }

/** A parada guarda a cópia do desfecho; a entrega e o link do mapa saem na leitura. */
export type MockRunStop = Omit<RunStop, 'delivery' | 'map_url'> & { delivery_id: string }
export type MockDeliveryRun = Omit<DeliveryRun, 'stops'> & { unit_id: string; stops: MockRunStop[] }

/** O link da saída, do entregador que ela tinha ao gerá-lo; no máximo um por saída. */
export interface MockCourierLink {
  run_id: string
  courier_id: string
  token: string
  issued_at: string
}

export interface MockEmail {
  id: string
  to: string
  subject: string
  body: string
  link: string | null
  sent_at: string
}

export interface MockDb {
  version: 1
  restaurants: MockRestaurant[]
  units: MockUnit[]
  users: MockUser[]
  sessions: MockSession[]
  setupTokens: MockSetupToken[]
  jobFunctions: MockJobFunction[]
  employees: Employee[]
  schedules: MockSchedule[]
  settings: Record<string, SchedulingSettings>
  /** Restaurante sem linha aqui usa as tolerâncias padrão. */
  tolerances: Record<string, TimeclockSettings>
  clocks: MockClock[]
  clockPeople: MockClockPerson[]
  clockLinks: MockClockLink[]
  punches: MockPunch[]
  products: MockProduct[]
  ingredients: MockIngredient[]
  stockEntries: MockStockEntry[]
  recipes: MockRecipe[]
  invoices: MockInvoice[]
  supplierItemLinks: MockSupplierItemLink[]
  salesDepletions: MockSalesDepletion[]
  reorderPoints: MockReorderPoint[]
  /** Quem ligou o e-mail de reposição, por unidade. */
  stockAlerts: Array<{ unit_id: string; user_id: string }>
  moduleSettings: MockModuleSettings[]
  menuItems: MockMenuItem[]
  soldOut: Array<{ unit_id: string; product_id: string }>
  diningTables: MockDiningTable[]
  tableServices: MockTableService[]
  tableOrders: MockTableOrder[]
  tillSubmissions: MockTillSubmission[]
  subscriptions: MockSubscription[]
  billing: MockBilling
  signups: MockSignup[]
  salesDays: MockSalesDay[]
  posConnections: MockPosConnection[]
  shopLinks: MockShopLink[]
  courierRuns: MockCourierRun[]
  couriers: MockCourier[]
  deliveries: MockDelivery[]
  deliveryRuns: MockDeliveryRun[]
  courierLinks: MockCourierLink[]
  outbox: MockEmail[]
}

const KEY = `${STORAGE_PREFIX}mock-db:v1`

let db: MockDb | null = null
let seedFn: (() => MockDb) | null = null
let persist = true

export function configureDb(seed: () => MockDb, options: { persist: boolean }): void {
  seedFn = seed
  persist = options.persist
  db = null
}

export function getDb(): MockDb {
  if (db) return db
  if (!seedFn) throw new Error('[mock] banco não configurado')
  const stored = persist ? readJson<MockDb | null>(KEY, null) : null
  // O banco salvo antes de uma coleção nova existir a recebe da semente, sem perder o que a pessoa fez.
  const seed = seedFn()
  db = stored && stored.version === 1 ? { ...seed, ...stored, users: withNames(stored.users, seed.users) } : seed
  return db
}

/** A conta de demonstração salva antes de haver nome (issue #450) recebe o da semente; o nome apagado é `null` e fica. */
const withNames = (stored: MockUser[], seed: MockUser[]): MockUser[] =>
  stored.map((user) => (user.name === undefined ? { ...user, name: seed.find((other) => other.id === user.id)?.name ?? null } : user))

export function saveDb(): void {
  if (persist && db) writeJson(KEY, db)
}

export function resetDb(): MockDb {
  removeKey(KEY)
  db = null
  const fresh = getDb()
  saveDb()
  return fresh
}
