import { lazy, Suspense, useEffect, type ComponentType, type ReactNode } from 'react'
import { createBrowserRouter, Navigate, Outlet, RouterProvider, useParams } from 'react-router-dom'
import { NotFoundPage } from '@/shared/ui/not-found-page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { RedirectIfAuthenticated, RequireAuth, useSession } from '@/entities/session'
import { rememberUnit } from '@/entities/workspace'
import { AppShell } from './layout/AppShell'
import { ModuleRoute } from './ModuleRoute'
import { SETTINGS_SECTIONS } from './settings-sections'

/** Lazy por página: cada feature vira um chunk (`page('features/x/XPage', 'XPage')`). */
function page<T>(loader: () => Promise<T>, name: keyof T) {
  return lazy(() => loader().then((m) => ({ default: m[name] as ComponentType })))
}

// ── públicas ────────────────────────────────────────────────────────────────
const LoginPage = page(() => import('@/features/auth'), 'LoginPage')
const ForgotPasswordPage = page(() => import('@/features/auth'), 'ForgotPasswordPage')
const SetPasswordPage = page(() => import('@/features/auth'), 'SetPasswordPage')
const SignupPage = page(() => import('@/features/auth'), 'SignupPage')
const ConfirmSignupPage = page(() => import('@/features/auth'), 'ConfirmSignupPage')
const TermsPage = page(() => import('@/features/auth'), 'TermsPage')
// ── shell ───────────────────────────────────────────────────────────────────
const HomePage = page(() => import('@/features/home'), 'HomePage')
const RestaurantsPage = page(() => import('@/features/platform'), 'RestaurantsPage')
const ChooseRestaurantPage = page(() => import('@/features/platform'), 'ChooseRestaurantPage')
const SubscriptionsPage = page(() => import('@/features/billing'), 'SubscriptionsPage')
const JobFunctionsPage = page(() => import('@/features/job-functions'), 'JobFunctionsPage')
const EmployeesPage = page(() => import('@/features/employees'), 'EmployeesPage')
const NewEmployeePage = page(() => import('@/features/employees'), 'NewEmployeePage')
const EmployeeDetailPage = page(() => import('@/features/employees'), 'EmployeeDetailPage')
const SchedulePage = page(() => import('@/features/schedules'), 'SchedulePage')
const SchedulePrintPage = page(() => import('@/features/schedules'), 'SchedulePrintPage')
const MySchedulePage = page(() => import('@/features/my-schedule'), 'MySchedulePage')
const ClockPeoplePage = page(() => import('@/features/timeclock'), 'ClockPeoplePage')
const TimeclockPage = page(() => import('@/features/timeclock'), 'TimeclockPage')
const StockPage = page(() => import('@/features/stock'), 'StockPage')
const StockCountPage = page(() => import('@/features/stock'), 'StockCountPage')
const InvoicesPage = page(() => import('@/features/stock'), 'InvoicesPage')
const SalesDepletionPage = page(() => import('@/features/stock'), 'SalesDepletionPage')
const ReplenishmentPage = page(() => import('@/features/stock'), 'ReplenishmentPage')
const ReceiveInvoicePage = page(() => import('@/features/stock'), 'ReceiveInvoicePage')
const ProductsPage = page(() => import('@/features/products'), 'ProductsPage')
const ImportProductsPage = page(() => import('@/features/products'), 'ImportProductsPage')
const RecipePage = page(() => import('@/features/products'), 'RecipePage')
const TablesPage = page(() => import('@/features/table-orders'), 'TablesPage')
const TableServicePage = page(() => import('@/features/table-orders'), 'TableServicePage')
const NewOrderPage = page(() => import('@/features/table-orders'), 'NewOrderPage')
const TableCodesPage = page(() => import('@/features/table-orders'), 'TableCodesPage')
const TillOrdersPage = page(() => import('@/features/table-orders'), 'TillOrdersPage')
const UnitMenuPage = page(() => import('@/features/menu'), 'UnitMenuPage')
const EditMenuPage = page(() => import('@/features/menu'), 'EditMenuPage')
const KitchenPage = page(() => import('@/features/table-orders'), 'KitchenPage')
const KitchenScreenPage = page(() => import('@/features/table-orders'), 'KitchenScreenPage')
const DeliveriesPage = page(() => import('@/features/deliveries'), 'DeliveriesPage')
const RunPage = page(() => import('@/features/deliveries'), 'RunPage')
const CouriersPage = page(() => import('@/features/deliveries'), 'CouriersPage')
const SalesPage = page(() => import('@/features/sales'), 'SalesPage')
const ImportSalesPage = page(() => import('@/features/sales'), 'ImportSalesPage')
const HubPage = page(() => import('@/features/hub'), 'HubPage')
const ModulesOverviewPage = page(() => import('@/features/modules'), 'ModulesOverviewPage')
const ModulePage = page(() => import('@/features/modules'), 'ModulePage')
const SettingsLayout = lazy(() => import('@/features/settings').then((m) => ({ default: m.SettingsLayout })))

/** Rotas `/u/:unitId/...`: lembra a unidade em foco para a próxima sessão. */
function UnitScope() {
  const { unitId } = useParams()
  const { userId } = useSession()
  useEffect(() => {
    if (unitId && userId) rememberUnit(userId, unitId)
  }, [unitId, userId])
  return <Outlet />
}

/**
 * `/` por papel: o admin da plataforma começa escolhendo em que restaurante entrar como dono
 * (issue #13); os papéis de tenant, no início do restaurante. Composição de duas features: mora no app.
 */
function HomeRoute() {
  const { role } = useSession()
  return role === 'platform_admin' ? <ChooseRestaurantPage /> : <HomePage />
}

/** Link antigo de escala → a tela única de Escala da mesma unidade. */
function ToSchedule({ print = false }: { print?: boolean }) {
  const { unitId, scheduleId } = useParams()
  return <Navigate to={print ? `/u/${unitId}/escala/${scheduleId}/imprimir` : `/u/${unitId}/escala`} replace />
}

function Public({ children }: { children: ReactNode }) {
  return <Suspense fallback={<div className="p-8"><PageSkeleton rows={2} /></div>}>{children}</Suspense>
}

export const routes = [
  { path: '/login', element: <Public><RedirectIfAuthenticated><LoginPage /></RedirectIfAuthenticated></Public> },
  { path: '/esqueci-senha', element: <Public><ForgotPasswordPage /></Public> },
  // Path FIXO: é o link que o backend monta no e-mail (`{APP_BASE_URL}/definir-senha?token=`).
  { path: '/definir-senha', element: <Public><SetPasswordPage /></Public> },
  // Fora do shell: a tela fixa da cozinha não tem menu nem cabeçalho.
  {
    path: '/u/:unitId/cozinha/tela-cheia',
    element: <RequireAuth><Public><KitchenScreenPage /></Public></RequireAuth>,
  },
  // Cadastro público (Stage 13.5 do backend).
  { path: '/cadastro', element: <Public><RedirectIfAuthenticated><SignupPage /></RedirectIfAuthenticated></Public> },
  { path: '/termos', element: <Public><TermsPage /></Public> },
  // Path FIXO: é o link do e-mail do cadastro (`{APP_BASE_URL}/confirmar-cadastro?token=`).
  { path: '/confirmar-cadastro', element: <Public><ConfirmSignupPage /></Public> },
  {
    path: '/',
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <HomeRoute /> },
      { path: 'plataforma/restaurantes', element: <RestaurantsPage /> },
      { path: 'plataforma/assinaturas', element: <SubscriptionsPage /> },
      { path: 'funcoes', element: <JobFunctionsPage /> },
      // Path FIXO: é o link do e-mail de publicação (`{APP_BASE_URL}/minha-escala?semana=`).
      { path: 'minha-escala', element: <MySchedulePage /> },
      {
        // O cadastro serve à ficha técnica e ao cardápio.
        element: <ModuleRoute id="inventory" or="table-orders" />,
        children: [
          { path: 'produtos', element: <ProductsPage /> },
          {
            path: 'produtos/importar',
            element: <ModuleRoute id="pos" />,
            children: [{ index: true, element: <ImportProductsPage /> }],
          },
        ],
      },
      {
        element: <ModuleRoute id="inventory" />,
        children: [{ path: 'produtos/:productId/ficha', element: <RecipePage /> }],
      },
      {
        element: <ModuleRoute id="table-orders" />,
        children: [{ path: 'cardapio', element: <EditMenuPage /> }],
      },
      {
        element: <ModuleRoute id="hub" />,
        children: [{ path: 'hub', element: <HubPage /> }],
      },
      { path: 'modulos', element: <ModulesOverviewPage /> },
      { path: 'modulos/:moduleId', element: <ModulePage /> },
      {
        path: 'u/:unitId',
        element: <UnitScope />,
        children: [
          { index: true, element: <Navigate to="equipe" replace /> },
          { path: 'equipe', element: <EmployeesPage /> },
          { path: 'equipe/novo', element: <NewEmployeePage /> },
          { path: 'equipe/:employeeId', element: <EmployeeDetailPage /> },
          { path: 'escala', element: <SchedulePage /> },
          { path: 'escala/:scheduleId/imprimir', element: <SchedulePrintPage /> },
          // Telas antigas (lista, leitura e editor por semana, calendário) viraram a Escala (#15).
          { path: 'escalas/:scheduleId/imprimir', element: <ToSchedule print /> },
          { path: 'escalas/*', element: <ToSchedule /> },
          { path: 'calendario', element: <ToSchedule /> },
          {
            path: 'ponto',
            element: <ModuleRoute id="timeclock" />,
            children: [
              { index: true, element: <TimeclockPage /> },
              { path: 'pessoas', element: <ClockPeoplePage /> },
            ],
          },
          {
            path: 'estoque',
            element: <ModuleRoute id="inventory" />,
            children: [
              { index: true, element: <StockPage /> },
              { path: 'contagem', element: <StockCountPage /> },
              { path: 'notas', element: <InvoicesPage /> },
              { path: 'notas/nova', element: <ReceiveInvoicePage /> },
              { path: 'baixa', element: <SalesDepletionPage /> },
              { path: 'reposicao', element: <ReplenishmentPage /> },
            ],
          },
          {
            path: 'vendas',
            element: <ModuleRoute id="pos" />,
            children: [
              { index: true, element: <SalesPage /> },
              { path: 'importar', element: <ImportSalesPage /> },
            ],
          },
          { path: 'mesas', element: <TablesPage /> },
          { path: 'mesas/qr-codes', element: <TableCodesPage /> },
          { path: 'mesas/caixa', element: <TillOrdersPage /> },
          { path: 'mesas/atendimento/:serviceId', element: <TableServicePage /> },
          { path: 'mesas/atendimento/:serviceId/novo-pedido', element: <NewOrderPage /> },
          { path: 'cozinha', element: <KitchenPage /> },
          {
            path: 'cardapio',
            element: <ModuleRoute id="table-orders" />,
            children: [{ index: true, element: <UnitMenuPage /> }],
          },
          {
            path: 'entregas',
            element: <ModuleRoute id="delivery" />,
            children: [
              { index: true, element: <DeliveriesPage /> },
              { path: 'saidas/:runId', element: <RunPage /> },
              { path: 'entregadores', element: <CouriersPage /> },
            ],
          },
        ],
      },
      {
        path: 'configuracoes',
        element: <SettingsLayout sections={SETTINGS_SECTIONS} />,
        children: [
          { index: true, element: <Navigate to={SETTINGS_SECTIONS[0]?.path ?? 'aparencia'} replace /> },
          ...SETTINGS_SECTIONS.map((s) => ({
            path: s.path,
            element: s.module ? <ModuleRoute id={s.module}>{s.element}</ModuleRoute> : s.element,
          })),
        ],
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]

const router = createBrowserRouter(routes)

export function AppRouter() {
  return <RouterProvider router={router} />
}
