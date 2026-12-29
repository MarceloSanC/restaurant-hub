/**
 * Ponte estável entre os tipos GERADOS do OpenAPI do backend e o app (ADR 0.0.0003).
 *
 * O app SEMPRE importa tipos de contrato daqui — nunca de `generated/types.ts`, que
 * `npm run gen:api` reescreve. Quando o backend renomear um schema, só este arquivo
 * muda. Contratos de rotas ainda PREVISTAS vivem em `planned.ts`; quando a Stage do
 * backend entregar, o tipo previsto é trocado por um alias daqui.
 */
import type { NaiveDateTime, Weekday } from '@/shared/lib/datetime'
import type { components } from './generated/types'

type Schemas = components['schemas']

// ── identity ────────────────────────────────────────────────────────────────
export type LoginRequest = Schemas['LoginRequest']
export type TokenResponse = Schemas['TokenResponse']
export type RefreshRequest = Schemas['RefreshRequest']
export type LogoutRequest = Schemas['LogoutRequest']
export type RequestPasswordResetRequest = Schemas['RequestPasswordResetRequest']
export type SetPasswordRequest = Schemas['SetPasswordRequest']
export type ProvisionRestaurantRequest = Schemas['ProvisionRestaurantRequest']
export type ProvisionedRestaurantResponse = Schemas['ProvisionedRestaurantResponse']
export type InviteOwnerRequest = Schemas['InviteOwnerRequest']
export type CorrectOwnerEmailRequest = Schemas['CorrectOwnerEmailRequest']
export type CreateUnitRequest = Schemas['CreateUnitRequest']
export type UnitResponse = Schemas['UnitResponse']
/** `PATCH /restaurants/{r}/units/{u}` (backend #236 e #451, ADR 0.0.0032): nome, fuso ou os dois. */
export type UpdateUnitRequest = Schemas['UpdateUnitRequest']
export type CreateUserRequest = Schemas['CreateUserRequest']
/** `POST /users/{u}/setup-link` (backend #451, ADR 0.0.0040): o link é credencial e só sai nesta resposta. */
export type SetupLinkResponse = Schemas['SetupLinkResponse']
export type InviteUserRequest = Schemas['InviteUserRequest']
/** `PUT /me/name`: a própria pessoa troca o nome da conta; `null` apaga (issue #437 do backend, ADR 0.0.0039). */
export type ChangeMyNameRequest = Schemas['ChangeMyNameRequest']
export type UserResponse = Schemas['UserResponse']
/**
 * `pending` = convidado que ainda não definiu a senha; `disabled` = conta desativada, e vence
 * `pending` (issue #259 do backend, ADR 0.0.0036).
 */
export type AccountStatus = Schemas['AccountStatus']
/**
 * Conta do restaurante — `GET /users` e a resposta do `PATCH` (backend #328, ADR 0.0.0035).
 * `unit_ids` traz TODOS os vínculos, inclusive os de unidade que quem pede não enxerga.
 */
export type UserSummary = Omit<Schemas['UserSummaryResponse'], 'role'> & { role: Role }
/** `PATCH /users/{id}`: só o que muda; `unit_ids` substitui a lista inteira. Corpo vazio é 422. */
export type UpdateUserAccessRequest = Schemas['UpdateUserAccessRequest']
export type MyRestaurantResponse = Schemas['MyRestaurantResponse']
/** Unidade que a conta enxerga em `GET /me` — sem `restaurant_id` (é o de `restaurant`). */
export type MyUnitResponse = Schemas['MyUnitResponse']
/**
 * `GET /me` (backend #258, ADR 0.0.0026): a conta do token, o restaurante e as unidades que
 * ela enxerga, em ordem de nome e id. `role` é `str` no OpenAPI; no fio são os literais de `Role`.
 * `impersonated_by` (backend #282, ADR 0.0.0028): `null` numa sessão comum; na sessão de acesso,
 * o admin — e então `role` é `owner`, mas `user_id`/`email` continuam os do admin.
 */
export type MeResponse = Omit<Schemas['MeResponse'], 'role'> & { role: Role }
/** Admin por trás de uma sessão de acesso como dono (`GET /me` › `impersonated_by`). */
export type ImpersonatorRef = Schemas['ImpersonatorResponse']
/** Corpo de `POST /auth/impersonation`; a resposta é um `TokenResponse`, como o login. */
export type ImpersonationRequest = Schemas['ImpersonationRequest']
/** Restaurante com as unidades — `GET /platform/restaurants`, só `platform_admin`. */
export type PlatformRestaurant = Schemas['PlatformRestaurantResponse']
export type PlatformUnit = Schemas['PlatformUnitResponse']

/** Papel de acesso — literal exato do fio (`role.py` do backend). */
export type Role = 'platform_admin' | 'owner' | 'manager' | 'hr' | 'employee'
export const ROLES: readonly Role[] = ['platform_admin', 'owner', 'manager', 'hr', 'employee']

// ── staff ───────────────────────────────────────────────────────────────────
export type JobFunctionResponse = Schemas['JobFunctionResponse']
export type CreateJobFunctionRequest = Schemas['CreateJobFunctionRequest']
/** `unit_ids: null` = todas as unidades, inclusive as futuras — exige `manage_tenant` (ADR 3.11.0001 §4–5). */
export type SetJobFunctionUnitsRequest = Schemas['SetJobFunctionUnitsRequest']
export type RenameJobFunctionRequest = Schemas['RenameJobFunctionRequest']
export type EmployeeResponse = Schemas['EmployeeResponse']
export type CreateEmployeeRequest = Schemas['CreateEmployeeRequest']
export type RenameEmployeeRequest = Schemas['RenameEmployeeRequest']
export type AssignJobFunctionsRequest = Schemas['AssignJobFunctionsRequest']
export type ChangeWorkloadProfileRequest = Schemas['ChangeWorkloadProfileRequest']
export type DeclareShiftPreferenceRequest = Schemas['DeclareShiftPreferenceRequest']
export type RegisterUnavailabilityRequest = Schemas['RegisterUnavailabilityRequest']
export type CopyEmployeeRequest = Schemas['CopyEmployeeRequest']
export type CreateLoginRequest = Schemas['CreateLoginRequest']
export type EmployeeLoginResponse = Schemas['EmployeeLoginResponse']
/** Conta existente nomeada por e-mail — vincular (R18) e trocar (R19) o login, Stage 3.10. */
export type ExistingLoginRequest = Schemas['ExistingLoginRequest']
export type UnavailabilityPayload = Schemas['UnavailabilityPayload']
export type FixedSchedulePayload = Schemas['FixedSchedulePayload']
export type OnDemandPayload = Schemas['OnDemandPayload']

/**
 * Perfil de jornada como união DISCRIMINADA. O OpenAPI gera `type: string` nos dois
 * payloads (o discriminador é `Literal` no Pydantic, mas sai sem `enum`), então
 * estreitamos aqui para o app poder fazer `switch (profile.type)`.
 */
export type WorkloadProfile = { type: 'fixed'; weekly_hours: string } | { type: 'on_demand' }

/** Período nomeado do dia — literal exato do fio. Ordem canônica do backend. */
export type DayPeriod = 'morning' | 'afternoon' | 'night' | 'overnight'
export const DAY_PERIODS: readonly DayPeriod[] = ['morning', 'afternoon', 'night', 'overnight']

/** Canal de entrega do login de funcionário. */
export type LoginDelivery = 'email' | 'link'

/** Funcionário com os campos estreitados (perfil discriminado, períodos tipados). */
export type Employee = Omit<EmployeeResponse, 'workload_profile' | 'shift_preference'> & {
  workload_profile: WorkloadProfile
  shift_preference: DayPeriod[] | null
}

// ── scheduling (Stage 4.5 do backend) ──────────────────────────────────────
// O OpenAPI gera `policy` e `mode` como `string` (Literal sem enum no Pydantic); estreitamos
// aqui, como no perfil de jornada, para o app poder fazer `switch (v.policy)`.
export type EnforcementMode = 'block' | 'warn'

export type PolicyKind =
  | 'overlap'
  | 'unavailability'
  | 'rest_between_shifts'
  | 'daily_cap'
  | 'weekly_cap'
  | 'workload'
  | 'function_mismatch'
  | 'over_coverage'
  | 'break_divergence'

export const POLICY_KINDS: readonly PolicyKind[] = [
  'overlap',
  'unavailability',
  'rest_between_shifts',
  'daily_cap',
  'weekly_cap',
  'workload',
  'function_mismatch',
  'over_coverage',
  'break_divergence',
]

/** Políticas cujos `assignment_ids` entram na chave de aceite (as agregadas não carregam alocações). */
export const POLICIES_KEYED_BY_ASSIGNMENT: ReadonlySet<PolicyKind> = new Set([
  'overlap',
  'unavailability',
  'function_mismatch',
  'over_coverage',
  'break_divergence',
])

/** Identidade de aceite de uma violação (ADR 4.2.0002 do backend). O cliente a ECOA como recebeu. */
export type ViolationKey = Omit<Schemas['ViolationKeyResponse'], 'policy'> & { policy: PolicyKind }

/** Violação de política: códigos e medidas; a frase é da UI (D-TEXT). `observed`/`limit` em texto decimal. */
export type Violation = Omit<Schemas['ViolationResponse'], 'policy' | 'mode' | 'key'> & {
  policy: PolicyKind
  mode: EnforcementMode
  key: ViolationKey
}

/** Aceite consciente de um aviso, com a medida que a gerente viu. */
export type Acknowledgement = Omit<Schemas['AcknowledgementPayload'], 'key'> & { key: ViolationKey }

/** Intervalo de parede (sem offset). Uma faixa (`BandResult`) já tem esta forma. */
export interface TimeRange {
  start: NaiveDateTime
  end: NaiveDateTime
  break_minutes: number
}

export type ScheduleSummary = Schemas['ScheduleSummaryResponse']
export type AssignmentResult = Schemas['AssignmentResponse']
/** `function_enabled_in_unit: false` = demanda órfã (a função deixou de valer na unidade, D-ORPHAN). */
export type DemandResult = Schemas['DemandResponse']
export type BandResult = Schemas['BandResponse']

export type ScheduleResult = Omit<Schemas['ScheduleResponse'], 'violations'> & { violations: Violation[] }
export type EvaluationResult = Omit<Schemas['EvaluationResponse'], 'schedule' | 'blocking' | 'warnings'> & {
  schedule: ScheduleResult
  blocking: Violation[]
  warnings: Violation[]
}
export type CalendarResult = Schemas['CalendarResponse']

// ── scheduling: auto-preenchimento (Stage 5.2 do backend, ADR 5.2.0001) ─────
/** Alocação proposta: já é a operação `assign_employee`, com o id que volta igual na publicação. */
export type ProposedAssignment = Omit<Schemas['ProposedAssignmentResponse'], 'op'> & { op: 'assign_employee' }

/** Por que alguém com a função não cobre a vaga; `policies` só vem vazia quando `already_in_band`. */
export type AutofillImpediment = Omit<Schemas['ImpedimentResponse'], 'policies'> & { policies: PolicyKind[] }

/** `reason` sai como `string` no OpenAPI; no fio são estes dois códigos. */
export type UnfilledDemand = Omit<Schemas['UnfilledDemandResponse'], 'reason' | 'impediments'> & {
  reason: 'no_active_holder' | 'holders_impeded'
  impediments: AutofillImpediment[]
}

/** A proposta sobre a escala gravada. Não grava: aplicar é publicar as `operations`. */
export type AutofillPreview = Omit<Schemas['AutofillPreviewResponse'], 'operations' | 'unfilled'> & {
  operations: ProposedAssignment[]
  unfilled: UnfilledDemand[]
}

/** Teto de operações de um lote (`MAX_BATCH` do backend, ADR 4.5.0003): acima dele é 422. */
export const MAX_BATCH_OPERATIONS = 500

/** Turno de "minha escala" — a rota é por unidade (`GET /units/{u}/my-schedule`), o turno não repete a unidade. */
export type MyShift = Schemas['MyShiftResponse']
export type MySchedule = Schemas['MyScheduleResponse']

type GeneratedOperation = Schemas['EvaluateScheduleRequest']['operations'][number]
/** O gerado torna obrigatório o campo com default do Pydantic; no fio ele é opcional. */
type WithOptionalCount<O> = O extends { op: 'assign_employee' }
  ? Omit<O, 'counts_toward_workload'> & { counts_toward_workload?: boolean }
  : O
/** As 11 operações do lote — união discriminada por `op` (cada variante com `extra="forbid"`). */
export type ScheduleOperation = WithOptionalCount<GeneratedOperation>
export type ScheduleOperationKind = ScheduleOperation['op']

export type CreateScheduleRequest = Schemas['CreateScheduleRequest']
export interface EvaluateScheduleRequest {
  expected_version: number
  operations: ScheduleOperation[]
}
export interface PublishScheduleRequest extends EvaluateScheduleRequest {
  acknowledgements: Acknowledgement[]
}

/** Os mesmos corpos como o gerado os descreve, com `counts_toward_workload` obrigatório: é o que a chamada tipada pede. */
export type EvaluateScheduleBody = Schemas['EvaluateScheduleRequest']
export type PublishScheduleBody = Schemas['PublishScheduleRequest']

// ── scheduling: configuração do restaurante (Stage 4.8 do backend) ─────────
// `GET /scheduling-settings` de todo papel do restaurante (`view_schedule_settings`, issue #319 do
// backend); `PUT` só do dono (`manage_schedule_settings`, ADR 4.8.0001). O
// OpenAPI gera dia, modo e direção como `string` (validados no domínio, não no schema); estreitamos.
// `notify_on_publish` (Stage 4.6) liga o e-mail da publicação; obrigatório no `PUT`.
export type PolicyRule = Omit<Schemas['PolicyRulePayload'], 'mode'> & { mode: EnforcementMode }

/** Políticas configuráveis (a indisponibilidade é fixa: sempre `block`). */
export type ConfigurablePolicy = Exclude<PolicyKind, 'unavailability'>

export type ValidationConfig = Omit<Schemas['ValidationConfigPayload'], ConfigurablePolicy | 'workload_direction'> &
  Record<ConfigurablePolicy, PolicyRule> & { workload_direction: 'excess' | 'both' }

/** `day_cutoff` em `HH:MM`, de 00:00 a 23:59. */
export type OperationalCalendar = Omit<Schemas['OperationalCalendarPayload'], 'week_start'> & { week_start: Weekday }

/** A configuração vigente; `version: 0` = nunca gravada (o servidor devolve os defaults). */
export type SchedulingSettings = Omit<Schemas['SchedulingSettingsResponse'], 'calendar' | 'validation'> & {
  calendar: OperationalCalendar
  validation: ValidationConfig
}

/** O `PUT` grava a configuração inteira sobre a versão lida (0 no primeiro). */
export type UpdateSchedulingSettingsRequest = Omit<SchedulingSettings, 'version'> & { expected_version: number }

/**
 * Corpo das recusas de scheduling (ADR 4.5.0002 do backend): `code` = nome da exceção em
 * snake_case sem `Error`; os campos de estado aparecem conforme o caso. Os códigos listados
 * são os que a UI trata; os demais (`invalid_time_range`, `duplicate_*`…) chegam como texto.
 */
export interface SchedulingErrorPayload {
  detail: string
  type: 'scheduling_error'
  code:
    | 'schedule_version_conflict'
    | 'schedule_period_taken'
    | 'identifier_in_use'
    | 'blocking_violations'
    | 'unacknowledged_violations'
    | 'inactive_staff_member'
    | 'inactive_allocations_in_use'
    | 'missing_staff_records'
    | 'job_function_not_enabled_in_unit'
    | 'invalid_schedule_request'
    | 'scheduling_settings_version_conflict'
    | 'invalid_day_cutoff'
    | 'invalid_weekday'
    | 'invalid_validation_config'
    | (string & {})
  /** Conflito de versão: `null` = a própria escala mudou (reler); id = uma vizinha mudou (reenviar o lote). */
  expected_version?: number
  current_version?: number
  changed_neighbour_id?: string | null
  violations?: Violation[]
  assignment_ids?: string[]
  count?: number
  job_function_id?: string
  id_type?: string
  value?: string
}

// ── catalog: produtos vendidos (Stage 9.1 do backend) ───────────────────────
/** `version` volta na edição como `expected_version`; não há rota de apagar (ADR 9.1.0001 do backend). */
export type Product = Schemas['ProductResponse']
export type ProductPage = Schemas['ProductPageResponse']
export type CreateProductRequest = Schemas['CreateProductRequest']
/** O `PUT` grava o cadastro inteiro sobre a versão lida; desativar é `active: false`. */
export type UpdateProductRequest = Schemas['UpdateProductRequest']

// ── catalog: produtos do PDV (Stage 10.5 do backend) ────────────────────────
/** Um produto do Eyemobile e o que o cadastro tem dele; `same_name` são os daqui sem código e com o mesmo nome. */
export type PosImportItem = Schemas['PosImportItemResponse']
export type PosImportPreview = Schemas['PosImportPreviewResponse']
/** Até 1000 itens somados; código ou produto repetido recusa o pedido inteiro. */
export type ImportPosProductsRequest = { create: Schemas['NewPosProductRequest'][]; link: Schemas['PosProductLinkRequest'][] }
export type PosImportResult = Schemas['PosImportResponse']
/** O item que ficou de fora; `product` é o que impediu, como está agora. */
export type SkippedPosProduct = Schemas['SkippedPosProductResponse']

// ── inventory: insumos, livro de estoque, nota de compra e ficha técnica (Stages 9.2 a 9.7 do backend) ──
// Quantidade viaja em texto decimal com ponto (`"12.500"`), nos dois sentidos.
export type Measure = Schemas['Measure']
export type IngredientResponse = Schemas['IngredientResponse']
export type CreateIngredientRequest = Schemas['CreateIngredientRequest']
export type RenameIngredientRequest = Schemas['RenameIngredientRequest']
/** Um insumo do restaurante e o saldo dele na unidade. */
export type StockItem = Schemas['StockItemResponse']
/** `kind` sai como `string` no OpenAPI; no fio são estes. `invoice` traz `invoice_id` e só sai com a nota inteira; `sale` traz `sales_day` e só muda refazendo o dia. */
export type StockEntryKind = 'receipt' | 'loss' | 'count' | 'reversal' | 'invoice' | 'sale'
/** Um lançamento do livro; na contagem, `balance_after` é o contado e `delta`, a diferença. */
export type StockEntry = Omit<Schemas['StockEntryResponse'], 'kind'> & { kind: StockEntryKind }
/** O lançamento no histórico, com o nome de quem o fez; a resposta da escrita não o traz. */
export type ListedStockEntry = Omit<Schemas['ListedStockEntryResponse'], 'kind'> & { kind: StockEntryKind }
/** `request_id` é sorteado na tela a cada envio: repetir com o mesmo devolve o lançamento já gravado. */
export type RecordMovementRequest = Schemas['RecordMovementRequest']
export type RecordCountRequest = Schemas['RecordCountRequest']
export type ReverseEntryRequest = Schemas['ReverseEntryRequest']
/** A ficha de um produto; `version` zero é "nunca teve ficha" e volta como `expected_version`. */
export type Recipe = Schemas['RecipeResponse']
/** A ficha inteira substitui a anterior; sem itens, o produto volta a contar como sem ficha. */
export type SaveRecipeRequest = Schemas['SaveRecipeRequest']
export type ProductWithoutRecipe = Schemas['ProductWithoutRecipeResponse']
/** A nota lida, sem nada gravado. */
export type InvoicePreview = Schemas['InvoicePreviewResponse']
/** `pending`: falta ligar o item, ou o fator dele não converte a quantidade. Com `not_stock`, alguém o deixou de fora: não lança nem pende. */
export type InvoiceItemPreview = Schemas['InvoiceItemPreviewResponse']
/** Traz em `not_stock_items` o que veio na nota e não lançou. */
export type ReceivedInvoice = Schemas['ReceivedInvoiceResponse']
/** A nota na lista, com o nome de quem a lançou e de quem a estornou; a resposta da escrita não os traz. */
export type ListedInvoice = Schemas['ListedInvoiceResponse']
export type LinkSupplierItemRequest = Schemas['LinkSupplierItemRequest']
export type SupplierItemLink = Schemas['SupplierItemLinkResponse']
/** Marca o item como "não é estoque" ou desfaz; ligar o item também tira a marca. */
export type SetNotStockRequest = Schemas['SetNotStockRequest']
export type NotStockMark = Schemas['NotStockResponse']
/** A baixa de um dia de venda ao lado do que ele baixaria agora; antes da primeira, é a prévia dela. */
export type SalesDepletion = Schemas['SalesDepletionResponse']
/** A baixa consultada, com o nome de quem a fez; a resposta da escrita não o traz. */
export type ConsultedSalesDepletion = Schemas['ConsultedSalesDepletionResponse']
/** `consumed` é o que a venda gasta pelas fichas de agora; `depleted`, o que está baixado. */
export type IngredientDepletion = Schemas['IngredientDepletionResponse']
export type NotDepleted = Schemas['NotDepletedResponse']
/** Insumo com ponto de reposição na unidade; `shortfall` é do saldo até o ponto. */
export type ReorderPoint = Schemas['ReorderPointResponse']
export type SetReorderPointRequest = Schemas['SetReorderPointRequest']
/** O aviso por e-mail, da própria pessoa e desta unidade. */
export type StockAlert = Schemas['StockAlertResponse']

// ── catalog: cardápio da unidade (Stage 11.3 do backend) ────────────────────
/** Só o produto ativo, posto no cardápio e com preço; o esgotado vem marcado. Preço em texto decimal (`"12.50"`). */
export type UnitMenu = Schemas['UnitMenuResponse']
export type MenuProduct = Schemas['OfferedProductResponse']
/** O cardápio de um produto, para quem edita; vale em todas as unidades. Versão 0 é "nunca gravado". */
export type MenuItem = Schemas['MenuItemResponse']
export type MenuItemPage = Schemas['MenuItemPageResponse']
export type EditMenuItemRequest = Schemas['EditMenuItemRequest']

// ── identity: módulos ligados (Stage 13.6 do backend) ───────────────────────
/** Cada módulo do produto e se está ligado; `version` volta na edição como `expected_version`. */
export type ModuleSettings = Schemas['ModuleSettingsResponse']
export type UpdateModuleSettingsRequest = Schemas['UpdateModuleSettingsRequest']

// ── ordering: mesas, atendimento e fila da cozinha (Stages 11.1 e 11.2 do backend) ──
export type DiningTable = Schemas['DiningTableResponse']
export type CreateTableRequest = Schemas['CreateTableRequest']
export type UpdateTableRequest = Schemas['UpdateTableRequest']
/** A mesa na lista da unidade, com o atendimento aberto nela, se houver. */
export type TableOverview = Schemas['TableOverviewResponse']
export type TableService = Schemas['TableServiceResponse']
/** O atendimento com os pedidos; `total` é a conta, sem os cancelados. */
export type TableServiceDetail = Schemas['TableServiceDetailResponse']
export type OrderStatus = Schemas['OrderStatus']
/** `version` volta na mudança de estado como `expected_version`. */
export type TableOrder = Schemas['OrderResponse']
/** O pedido lido no atendimento e na cozinha, com o nome de quem o lançou; a resposta da escrita não o traz. */
export type ListedTableOrder = Schemas['ListedOrderResponse']
/** Um item a lançar; nome e preço quem põe é o servidor. */
export type OrderItemRequest = Schemas['OrderItemRequest']
/** `request_id` é sorteado na tela a cada envio: repetir com o mesmo devolve o pedido já lançado. */
export type PlaceOrderRequest = Schemas['PlaceOrderRequest']
export type ChangeOrderStatusRequest = Schemas['ChangeOrderStatusRequest']
export type QueuedOrder = Schemas['QueuedOrderResponse']

// ── ordering: a lista do caixa (Stage 11.5 do backend) ──────────────────────
/** Um pedido que não está no caixa como devia; `version` volta em cada ação como `expected_version`. */
export type TillOrder = Schemas['TillOrderResponse']
/** `sends_orders` falso: os pedidos de mesa não vão sozinhos, e a lista do caixa fica vazia. */
export type TillSending = Schemas['TillSendingResponse']
export type TillTask = Schemas['TillTask']
export type TillProblem = Schemas['TillProblem']
export type SettleTillOrderRequest = Schemas['SettleTillOrderRequest']
export type SeenTillOrderRequest = Schemas['SeenTillOrderRequest']

// ── ordering: o cliente na mesa, sem login (Stage 11.4 do backend) ──────────
/** `visit_id` é o atendimento aberto e volta no pedido; nulo enquanto a equipe não abre a mesa. */
export type CustomerMenu = Schemas['CustomerMenuResponse']
/** Só os pedidos do atendimento aberto agora; `total` é a conta, sem os cancelados. */
export type CustomerOrders = Schemas['CustomerOrdersResponse']
export type CustomerOrder = Schemas['CustomerOrderResponse']
/** `request_id` é sorteado no aparelho a cada envio: repetir com o mesmo não cria outro pedido. */
export type PlaceCustomerOrderRequest = Schemas['PlaceCustomerOrderRequest']

// ── billing: assinatura do restaurante e cobrança (Stages 13.2 e 13.3 do backend) ──
// Dinheiro viaja em texto decimal com ponto e duas casas (`"150.00"`), nos dois sentidos.
/** `unit_price` e `monthly_amount` são `null` sem preço definido; `read_only*`, com o bloqueio desligado no servidor. */
export type Subscription = Schemas['SubscriptionResponse']
export type SubscriptionStatus = Schemas['SubscriptionStatus']
export type PaymentMethod = Schemas['PaymentMethod']
export type IssueChargeRequest = Schemas['IssueChargeRequest']
/** `paid`: já estava paga, e a assinatura foi estendida; `payment_page_url` só vem na aberta. */
export type Charge = Schemas['ChargeResponse']
export type RecordPaymentRequest = Schemas['RecordPaymentRequest']

// ── billing: cadastro público (Stage 13.5 do backend; pedir e confirmar só existem com ele ligado) ──
/** Responde sempre; fechado, `terms_version` é `null`. */
export type SignupAvailability = Schemas['SignupAvailabilityResponse']
/** 202 com corpo vazio, haja conta com o e-mail ou não (ADR 13.5.0002 do backend). */
export type SignupRequest = Schemas['SignupRequest']
export type ConfirmSignupRequest = Schemas['ConfirmSignupRequest']
/** `setup_link` é o `/definir-senha?token=` do dono. */
export type ConfirmSignupResponse = Schemas['ConfirmSignupResponse']

// ── pos: venda por dia e ligação com o PDV (Stages 10.1 a 10.3 do backend) ──
// Dinheiro e quantidade viajam em texto decimal com ponto (`"1234.50"`, `"34.000"`).
/** `source` sai como `string` no OpenAPI; no fio são estes dois. */
export type SalesSource = 'file' | 'sync'
/** Os totais do mês; o dia fora de `days` não foi importado (≠ dia importado sem venda). */
export type SalesMonth = Omit<Schemas['SalesMonthResponse'], 'days'> & { days: SalesDayTotal[] }
export type SalesDayTotal = Omit<Schemas['SalesDayTotalResponse'], 'source'> & { source: SalesSource }
/** A venda do dia, por produto; `imported_by` é `null` na sincronização agendada. */
export type SalesDay = Omit<Schemas['SalesDayResponse'], 'source'> & { source: SalesSource }
export type SoldProduct = Schemas['SoldProductResponse']
export type ImportedDay = Schemas['ImportedDayResponse']
export type ImportSalesFileResponse = Schemas['ImportSalesFileResponse']
/** Corpo do 422 `sales_file_rejected`; o OpenAPI não o descreve (ADR 10.1.0002 do backend). */
export interface SalesFileProblem {
  line: number
  /** `null` = o defeito é da linha ou do arquivo inteiro. */
  column: string | null
  reason: string
}
export type SyncSalesRequest = Schemas['SyncSalesRequest']
export type SyncSalesResponse = Schemas['SyncSalesResponse']
/** A chave gravada não volta em resposta nenhuma. */
export type PosConnection = Schemas['PosConnectionResponse']
export type SavePosCredentialsRequest = Schemas['SavePosCredentialsRequest']
export type PosShop = Schemas['PosShopResponse']
export type ShopLink = Schemas['ShopLinkResponse']

// ── delivery: a saída aberta pelo link do entregador (Stage 12.4 do backend) ──
// Sem login: o código do link vai no cabeçalho `Courier-Token`. Valor a receber em texto decimal (`"45.00"`).
/** `status` só sai `planned` ou `en_route`: encerrada ou cancelada, o link não abre. */
export type CourierRun = Schemas['CourierRunResponse']
/** `customer`, `note` e `map_url` nulos: o dado do cliente venceu o prazo de guarda. */
export type CourierStop = Schemas['CourierStopResponse']
export type CourierOutcomeRequest = Schemas['DeliveredRequest'] | Schemas['NotDeliveredRequest']
/** `run_finished`: era a última parada, e o link não abre mais nada. */
export type CourierOutcome = Schemas['CourierOutcomeResponse']

// ── delivery: entregadores, entregas e saídas (Stages 12.2 a 12.4 do backend) ──
// Dinheiro viaja em texto decimal com ponto (`"45.90"`), nos dois sentidos; toda `version` volta como `expected_version`.
export type Courier = Schemas['CourierResponse']
export type CreateCourierRequest = Schemas['CreateCourierRequest']
/** O cadastro inteiro; `active: false` desativa. */
export type UpdateCourierRequest = Schemas['UpdateCourierRequest']
export type DeliveryStatus = Schemas['DeliveryStatus']
export type NotDeliveredReason = Schemas['NotDeliveredReason']
/** `customer` nulo = o dado do cliente já foi apagado (90 dias, ADR 12.1.0002 do backend). */
export type Delivery = Schemas['DeliveryResponse']
export type CreateDeliveryRequest = Schemas['CreateDeliveryRequest']
export type UpdateDeliveryRequest = Schemas['UpdateDeliveryRequest']
/** `day` é o dia no fuso da unidade; sem pedir um, é hoje, e só hoje traz o que ficou aberto de dias anteriores. */
export type DeliveryDay = Schemas['DeliveryDayResponse']
export type RunStatus = Schemas['RunStatus']
export type DeliveryRun = Schemas['RunResponse']
/** `delivery` é a entrega como está agora; `outcome`, o que houve nesta saída. */
export type RunStop = Schemas['RunStopResponse']
export type RunDay = Schemas['RunDayResponse']
export type CreateRunRequest = Schemas['CreateRunRequest']
/** O entregador e a lista de paradas inteiros, na ordem. */
export type UpdateRunRequest = Schemas['UpdateRunRequest']
/** Desde quando o link da saída vale; `null` se nenhum vale. O valor só sai ao gerar. */
export type CourierLink = Schemas['CourierLinkResponse']
export type IssuedCourierLink = Schemas['IssuedCourierLinkResponse']

// ── timeclock: previsto × realizado e pessoas do relógio (Stage 7.5 do backend) ──
// Desconhecido é `null`, nunca zero nem falta (ADR 7.5.0001 do backend).
export type AttendanceStatus = Schemas['AttendanceStatus']
/** `covered_until` nulo = não se sabe até quando há marcação: nenhuma linha é falta. */
export type AttendanceReport = Schemas['AttendanceResponse']
/** Horários no relógio da unidade, sem fuso; `linked: false` é sempre `pending`. */
export type AttendanceRow = Schemas['AttendanceRowResponse']
export type ClockSource = Schemas['ClockSourceResponse']
export type SyncTimeRecordsRequest = Schemas['SyncTimeRecordsRequest']
/** Uma página da leitura do relógio; com `has_more`, chamar de novo. */
export type SyncTimeRecordsResponse = Schemas['SyncResponse']
export type ClockPeople = Schemas['ClockPeopleResponse']
export type ClockPerson = Schemas['ClockPersonResponse']
export type LinkClockPersonRequest = Schemas['LinkClockPersonRequest']
/** Só o dono as lê e grava aqui; os outros papéis as leem em `tolerances`, no relatório. */
export type TimeclockSettings = Schemas['TimeclockSettingsResponse']
export type UpdateTimeclockSettingsRequest = Schemas['TimeclockSettingsRequest']

// ── hub: painéis da operação (Stage 8.2 do backend) ─────────────────────────
/** Uma linha por dia e unidade, nula no dia sem escala; `units` diz quais unidades entraram. */
export type HubOverview = Schemas['HubOverviewResponse']
export type HubUnit = Schemas['HubUnitResponse']
/** `worked_minutes` se compara com `compared_minutes`, o previsto dos mesmos turnos. */
export type HubHours = Schemas['HubHoursResponse']

// ── servidor ────────────────────────────────────────────────────────────────
/** `GET /health`, na raiz do servidor e sem credencial; `unavailable` vem com 503 (ADR 0.0.0033 do backend). */
export type HealthResponse = Schemas['HealthResponse']

/** Envelope de erro do backend (A.1). */
export interface ErrorEnvelope {
  detail: string
  type: string
}
