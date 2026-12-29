#!/usr/bin/env node
/**
 * Roteiro de validação LIVE por papel (issue #293): o que a tela mostra ou esconde para o admin da
 * plataforma, o dono, o gerente, o RH e a funcionária, nas rotas reais de hoje (login, início,
 * equipe, funções, escalas, estoque, notas de compra, mesas, cozinha, produtos, ficha técnica,
 * minha escala, configurações). Só lê; o que grava está nos outros roteiros da pasta.
 *
 * O esperado de cada papel é DERIVADO do mapa papel → permissões do backend
 * (`backend/src/restaurant_hub/features/identity/domain/value_objects/role.py`), espelhado em
 * `src/entities/session/access.ts`.
 * Mudou o mapa lá, muda `PERMISSIONS` aqui.
 *
 * Não depende de dado específico: a unidade em foco sai do próprio menu lateral, e cada conta entra
 * num contexto de navegador novo (sem storage herdado). Não entra no CI nem no build.
 * Pré-requisitos, criação das contas e variáveis: `scripts/live-smoke/README.md`.
 *
 * Uso:
 *   npm run smoke:live -- --out live-smoke.log       (SPA com VITE_USE_MOCK=false)
 *   npm run smoke:live -- --demo --out demo.log      (contra o modo demonstração, só para testar o roteiro)
 *
 * Exit codes: 0 nenhuma verificação falhou · 1 alguma falhou · 2 erro de ambiente
 */
import { existsSync, writeFileSync } from 'node:fs'
import { parseArgs } from 'node:util'
import puppeteer from 'puppeteer-core'

const { values: args } = parseArgs({
  options: {
    out: { type: 'string' },
    demo: { type: 'boolean', default: false },
    help: { type: 'boolean', short: 'h', default: false },
  },
})
if (args.help) {
  console.log('uso: npm run smoke:live -- [--out <arquivo>] [--demo]   (variáveis: scripts/live-smoke/README.md)')
  process.exit(0)
}

const SPA = (process.env.SPA_URL ?? 'http://localhost:5173').replace(/\/$/, '')
const PASSWORD = process.env.LIVE_PASSWORD
const TIMEOUT = Number(process.env.LIVE_TIMEOUT_MS ?? 15000)

/** Espelho do mapa do backend (role.py). */
const PERMISSIONS = {
  platform_admin: ['manage_platform'],
  owner: [
    'manage_tenant', 'manage_users', 'view_users', 'manage_staff', 'manage_job_functions', 'view_schedule',
    'manage_schedule', 'view_own_schedule', 'manage_schedule_settings', 'view_schedule_settings',
    'deactivate_users', 'manage_products', 'manage_stock', 'operate_menu', 'operate_ordering', 'manage_tables',
    'manage_attendance', 'view_hub', 'manage_sales', 'manage_pos_connection', 'manage_deliveries',
  ],
  manager: [
    'manage_users', 'view_users', 'manage_staff', 'manage_job_functions', 'view_schedule', 'manage_schedule',
    'view_own_schedule', 'view_schedule_settings', 'manage_products', 'manage_stock', 'operate_menu',
    'operate_ordering', 'manage_tables', 'manage_attendance', 'view_hub', 'manage_sales', 'manage_deliveries',
  ],
  hr: [
    'manage_users', 'view_users', 'manage_staff', 'manage_job_functions', 'view_schedule', 'view_own_schedule',
    'view_schedule_settings', 'deactivate_users', 'operate_menu', 'operate_ordering', 'manage_attendance',
  ],
  employee: ['view_own_schedule', 'view_schedule_settings', 'operate_menu', 'operate_ordering'],
}

const ACCOUNTS = [
  { role: 'platform_admin', label: 'admin', env: 'LIVE_ADMIN' },
  { role: 'owner', label: 'dono', env: 'LIVE_OWNER' },
  { role: 'manager', label: 'gerente', env: 'LIVE_MANAGER' },
  { role: 'hr', label: 'RH', env: 'LIVE_HR' },
  { role: 'employee', label: 'funcionária', env: 'LIVE_EMPLOYEE' },
].map((a) => ({ ...a, email: process.env[a.env] }))

/**
 * Itens do menu lateral que o roteiro confere (`src/app/navigation.ts`), reconhecidos pelo path
 * do link — o rótulo pode mudar sem quebrar o roteiro. `module` é o módulo de que o item depende, com
 * o nome da API (numa lista, basta um ligado): desligado no `GET /module-settings` do restaurante, o item some para todo papel.
 */
const NAV_ITEMS = [
  { name: 'Restaurantes', path: /^\/plataforma\/restaurantes$/, shown: (role, can) => can('manage_platform') },
  { name: 'Assinaturas', path: /^\/plataforma\/assinaturas$/, shown: (role, can) => can('manage_platform') },
  { name: 'Equipe', path: /^\/u\/[^/]+\/equipe$/, shown: (role, can) => tenantUnitRole(role) && can('manage_staff') },
  { name: 'Escala', path: /^\/u\/[^/]+\/escala$/, shown: (role, can) => tenantUnitRole(role) && can('view_schedule') },
  { name: 'Ponto', path: /^\/u\/[^/]+\/ponto$/, module: 'timeclock', shown: (role, can) => tenantUnitRole(role) && can('manage_attendance') },
  { name: 'Estoque', path: /^\/u\/[^/]+\/estoque$/, module: 'inventory', shown: (role, can) => tenantUnitRole(role) && can('manage_stock') },
  { name: 'Mesas', path: /^\/u\/[^/]+\/mesas$/, module: 'ordering', shown: (role, can) => can('operate_ordering') },
  { name: 'Cozinha', path: /^\/u\/[^/]+\/cozinha$/, module: 'ordering', shown: (role, can) => can('operate_ordering') },
  { name: 'Cardápio', path: /^\/u\/[^/]+\/cardapio$/, module: 'ordering', shown: (role, can) => can('operate_menu') },
  { name: 'Vendas', path: /^\/u\/[^/]+\/vendas$/, module: 'pos', shown: (role, can) => tenantUnitRole(role) && can('manage_sales') },
  { name: 'Entregas', path: /^\/u\/[^/]+\/entregas$/, module: 'delivery', shown: (role, can) => tenantUnitRole(role) && can('manage_deliveries') },
  { name: 'Minha escala', path: /^\/minha-escala$/, shown: (role, can) => role !== 'platform_admin' && can('view_own_schedule') },
  { name: 'Funções', path: /^\/funcoes$/, shown: (role, can) => role !== 'platform_admin' && can('manage_job_functions') },
  { name: 'Produtos', path: /^\/produtos$/, module: ['inventory', 'ordering'], shown: (role, can) => role !== 'platform_admin' && can('manage_products') },
  { name: 'Hub de análise', path: /^\/hub$/, module: 'hub', shown: (role, can) => role !== 'platform_admin' && can('view_hub') },
  { name: 'Configurações', path: /^\/configuracoes$/, shown: () => true },
]
/** Seções de Configurações, a permissão que as mostra e o módulo de que dependem (`src/app/settings-sections.tsx`). */
const SETTINGS_SECTIONS = [
  { label: 'Restaurante e unidades', path: 'unidades', permission: 'manage_tenant' },
  { label: 'Usuários e acessos', path: 'usuarios', permission: 'manage_users' },
  { label: 'Escala e validações', path: 'escala', permission: 'view_schedule' },
  { label: 'Ponto', path: 'ponto', permission: 'manage_tenant', module: 'timeclock' },
  { label: 'Eyemobile', path: 'eyemobile', permission: 'manage_pos_connection', module: 'pos' },
  { label: 'Módulos', path: 'modulos', permission: 'manage_tenant' },
  { label: 'Assinatura', path: 'assinatura', permission: 'manage_tenant' },
  { label: 'Aparência', path: 'aparencia' },
  { label: 'Minha conta', path: 'conta' },
  { label: 'Sistema e API', path: 'sistema' },
]

function tenantUnitRole(role) {
  return role !== 'platform_admin' && role !== 'employee'
}

const CHROME_CANDIDATES = [
  process.env.CHROME_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome',
  '/usr/bin/google-chrome-stable',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
].filter(Boolean)

// ── saída ──────────────────────────────────────────────────────────────────
const lines = []
const tally = { OK: 0, FALHOU: 0, PULADO: 0 }
function emit(status, label, check, detail = '') {
  tally[status] += 1
  const line = `${status.padEnd(7)} ${label.padEnd(12)} ${check}${detail ? ` — ${detail}` : ''}`
  lines.push(line)
  console.log(line)
}
const report = (ok, label, check, detail = '') => emit(ok ? 'OK' : 'FALHOU', label, check, ok ? '' : detail)
const reportInfo = (ok, label, check, detail) => emit(ok ? 'OK' : 'FALHOU', label, check, detail)

function writeLog(extra = []) {
  if (!args.out) return
  writeFileSync(args.out, [...lines, ...extra, ''].join('\n'))
}
function fatal(message) {
  const line = `ERRO    ${message}`
  lines.push(line)
  console.error(line)
  writeLog()
  process.exit(2)
}

// ── ambiente ───────────────────────────────────────────────────────────────
const header = `live-smoke roles — SPA ${SPA} · modo esperado: ${args.demo ? 'demonstração' : 'live'} · ${new Date().toISOString()}`
lines.push(header)
console.log(header)
if (!PASSWORD) fatal('falta LIVE_PASSWORD (senha comum das contas; ver scripts/live-smoke/README.md)')
const chromePath = CHROME_CANDIDATES.find((p) => existsSync(p))
if (!chromePath) fatal('Chrome não encontrado; informe CHROME_PATH')
const spaUp = await fetch(SPA).catch(() => null)
if (!spaUp?.ok) fatal(`a SPA não respondeu em ${SPA} (rode \`npm run dev\` com VITE_USE_MOCK=false)`)

// ── navegador ──────────────────────────────────────────────────────────────
const browser = await puppeteer.launch({
  executablePath: chromePath,
  headless: true,
  defaultViewport: { width: 1360, height: 900 },
  args: ['--no-first-run', '--no-default-browser-check'],
})

/** Texto visível normalizado de `main` (ou do body, antes do shell existir). */
const mainText = (page) =>
  page.evaluate(() => (document.querySelector('main') ?? document.body).innerText.replace(/\s+/g, ' '))
/** Texto da seção de Configurações aberta, sem o menu de seções (que tem selos de outras telas). */
const settingsText = (page) =>
  page.evaluate(() => {
    const main = document.querySelector('main').cloneNode(true)
    main.querySelector('nav[aria-label="Seções de configuração"]')?.remove()
    return main.textContent.replace(/\s+/g, ' ')
  })
const h1Text = (page) => page.evaluate(() => document.querySelector('main h1')?.textContent?.trim() ?? null)

/** Espera o título da página e o fim dos carregamentos (`PageSkeleton` tem aria-busy). */
async function waitPage(page, title) {
  await page.waitForFunction(
    (t) => {
      const main = document.querySelector('main')
      if (!main) return false
      const h1 = main.querySelector('h1')?.textContent?.trim()
      return (t === null || h1 === t) && !main.querySelector('[aria-busy="true"]')
    },
    { timeout: TIMEOUT },
    title,
  )
  // Uma volta a mais para as queries dependentes (ex.: botões que esperam `isSuccess`).
  await new Promise((resolve) => setTimeout(resolve, 400))
}

async function hasButton(page, name) {
  return page.evaluate(
    (n) => [...document.querySelectorAll('main button, main a')].some((el) => el.textContent.trim() === n || el.getAttribute('aria-label') === n),
    name,
  )
}

async function clickButton(page, name) {
  await page.evaluate((n) => [...document.querySelectorAll('main button')].find((el) => el.textContent.trim() === n).click(), name)
}

async function visit(page, path, title) {
  await page.goto(`${SPA}${path}`, { waitUntil: 'domcontentloaded' })
  await waitPage(page, title)
}

// ── roteiro por papel ──────────────────────────────────────────────────────
async function runAccount(account) {
  const { role, label, email } = account
  const can = (p) => PERMISSIONS[role].includes(p)
  const context = await browser.createBrowserContext()
  const page = await context.newPage()
  const consoleErrors = []
  const apiResponses = []
  // Módulos ligados no restaurante, pela última resposta do servidor. O admin e a demo (sem HTTP) não têm:
  // `moduleOn` cai no default do backend.
  let modules = null
  // A assinatura, pela última resposta do servidor: só o dono a lê.
  let subscription = null
  const moduleOn = (name) => !name || [name].flat().some((one) => modules?.[one] ?? true)
  page.on('console', (msg) => {
    // Dia que ninguém importou é 404 esperado: o navegador o escreve no console e a tela o explica.
    const notImported = /404/.test(msg.text()) && /\/(sales\/days|sales-depletions)\/[\d-]+$/.test(msg.location().url ?? '')
    if (msg.type() === 'error' && !notImported) consoleErrors.push(msg.text())
  })
  page.on('pageerror', (error) => consoleErrors.push(error.message))
  page.on('response', (response) => {
    if (response.url().includes('/api/v1/')) apiResponses.push({ url: response.url(), status: response.status() })
    if (response.url().endsWith('/api/v1/module-settings') && response.ok() && response.request().method() !== 'OPTIONS') {
      response.json().then((body) => (modules = body.modules), () => {})
    }
    if (response.url().endsWith('/api/v1/subscription') && response.ok() && response.request().method() === 'GET') {
      response.json().then((body) => (subscription = body), () => {})
    }
  })

  // Cada passo isolado: uma falha vira FALHOU e o roteiro segue para o próximo.
  const step = async (check, fn) => {
    try {
      await fn()
    } catch (error) {
      const where = await page.evaluate(() => location.pathname).catch(() => '?')
      report(false, label, check, `${error.message.split('\n')[0]} (em ${where})`)
    }
  }

  try {
    // 1. Login pela tela.
    let loggedIn = false
    await step('entra pela tela de login', async () => {
      await page.goto(`${SPA}/login`, { waitUntil: 'domcontentloaded' })
      await page.waitForSelector('#email', { timeout: TIMEOUT })
      const demoPanel = await page.$('#demo-title')
      if (Boolean(demoPanel) !== args.demo) {
        throw new Error(
          args.demo
            ? 'a SPA não está em modo demonstração (sem contas demo na tela de login)'
            : 'a SPA está em modo demonstração (VITE_USE_MOCK=true); suba com VITE_USE_MOCK=false ou passe --demo',
        )
      }
      await page.type('#email', email)
      await page.type('#password', PASSWORD)
      await page.click('form button[type="submit"]')
      await page.waitForFunction(() => !location.pathname.startsWith('/login') && document.querySelector('main h1'), {
        timeout: TIMEOUT,
      }).catch(async () => {
        const alert = await page.evaluate(() => document.querySelector('[role="alert"]')?.textContent?.trim())
        throw new Error(alert ? `login recusado: ${alert}` : 'não saiu da tela de login')
      })
      loggedIn = true
      report(true, label, 'entra pela tela de login')
    })
    if (!loggedIn) return

    // 2. Início.
    await step('início carrega', async () => {
      // O admin da plataforma começa escolhendo a empresa (issue #13).
      await waitPage(page, role === 'platform_admin' ? 'Escolher empresa' : 'Início')
      const text = await mainText(page)
      report(!/Acesso negado|Não foi possível carregar/.test(text), label, 'início carrega', `início mostra erro: ${text.slice(0, 120)}`)
    })

    // 3. Menu lateral e seletor de unidade.
    let navHrefs = []
    await step('menu lateral', async () => {
      navHrefs = await page.$$eval('nav[aria-label="Navegação principal"] a', (as) => as.map((a) => new URL(a.href).pathname))
      const wrong = []
      for (const item of NAV_ITEMS) {
        const expected = item.shown(role, can) && moduleOn(item.module)
        const actual = navHrefs.some((h) => item.path.test(h))
        if (expected !== actual) wrong.push(`${item.name} ${actual ? 'aparece' : 'falta'}`)
      }
      const shown = NAV_ITEMS.filter((i) => i.shown(role, can) && moduleOn(i.module)).map((i) => i.name)
      reportInfo(wrong.length === 0, label, 'menu lateral mostra só o que o papel usa', wrong.length ? wrong.join(', ') : `[${shown.join(', ')}]`)
    })
    await step('seletor de unidade', async () => {
      const present = Boolean(await page.$('button[aria-label="Trocar de unidade"]'))
      const expected = tenantUnitRole(role)
      report(present === expected, label, `seletor de unidade ${expected ? 'presente' : 'ausente'}`, present ? 'apareceu' : 'não apareceu')
    })
    const navPath = (re) => navHrefs.find((h) => re.test(h))

    // 4. Equipe (só quem tem manage_staff vê o link; a unidade vem dele).
    if (can('manage_staff') && tenantUnitRole(role)) {
      await step('equipe', async () => {
        const path = navPath(/^\/u\/[^/]+\/equipe$/)
        if (!path) throw new Error('sem link de Equipe no menu para descobrir a unidade')
        await visit(page, path, 'Equipe')
        report(await hasButton(page, 'Novo funcionário'), label, 'equipe: "Novo funcionário" presente', 'botão ausente')
      })
    }

    // 5. Funções.
    if (role !== 'platform_admin' && can('manage_job_functions')) {
      await step('funções', async () => {
        await visit(page, '/funcoes', 'Funções')
        report(await hasButton(page, 'Nova função'), label, 'funções: "Nova função" presente', 'botão ausente')
      })
    }

    // 6. Escala (tela única, Stage 4.1): montar só com manage_schedule (o RH lê e não monta).
    if (can('view_schedule') && tenantUnitRole(role)) {
      await step('escala', async () => {
        const path = navPath(/^\/u\/[^/]+\/escala$/)
        if (!path) throw new Error('sem link de Escala no menu (módulo Escala desligado?)')
        await visit(page, path, 'Escala')
        const text = await mainText(page)
        if (/Acesso negado|Não foi possível carregar/.test(text)) throw new Error(`escala com erro: ${text.slice(0, 120)}`)
        const present = await hasButton(page, 'Adicionar turno')
        const expected = can('manage_schedule')
        report(present === expected, label, `escala: "Adicionar turno" ${expected ? 'presente' : 'ausente'}`, present ? 'apareceu' : 'não apareceu')
      })
      // Auto-preenchimento (Stage 5.2 do backend): abre a proposta e fecha sem aplicar.
      if (can('manage_schedule')) {
        await step('auto-preenchimento', async () => {
          const check = 'escala: "Preencher automaticamente" traz a proposta do servidor'
          if (!(await hasButton(page, 'Preencher automaticamente'))) {
            emit('PULADO', label, check, 'a semana em foco não tem escala criada')
            return
          }
          await clickButton(page, 'Preencher automaticamente')
          await page.waitForFunction(
            () => {
              const dialog = document.querySelector('[role="dialog"]')
              return dialog && !dialog.querySelector('[aria-busy="true"]')
            },
            { timeout: TIMEOUT },
          )
          const dialog = await page.evaluate(() => document.querySelector('[role="dialog"]').innerText.replace(/\s+/g, ' '))
          report(dialog.includes('Alocações propostas') && !/Prévia|em desenvolvimento/.test(dialog), label, check, dialog.slice(0, 200))
          await page.keyboard.press('Escape')
        })
      }
    }

    // 7. Estoque da unidade e contagem (Stage 9.2 do backend): lê, abre o histórico, não lança nada.
    if (can('manage_stock') && tenantUnitRole(role) && moduleOn('inventory')) {
      await step('estoque', async () => {
        const path = navPath(/^\/u\/[^/]+\/estoque$/)
        if (!path) throw new Error('sem link de Estoque no menu (módulo Estoque desligado?)')
        await visit(page, path, 'Estoque')
        const text = await mainText(page)
        const live = !/Prévia|em desenvolvimento|Acesso negado|Não foi possível carregar/.test(text)
        report(live && (await hasButton(page, 'Novo insumo')), label, 'estoque: saldo da rota real, com "Novo insumo", sem selo de prévia', text.slice(0, 160))

        await visit(page, `${path}/notas`, 'Notas de compra')
        const invoices = await mainText(page)
        const listed = /Nenhuma nota lançada|Nota nº/.test(invoices) && (await hasButton(page, 'Lançar nota'))
        report(listed, label, 'notas de compra: lista da rota real, com "Lançar nota"', invoices.slice(0, 160))
        await visit(page, `${path}/baixa`, 'Baixa do dia')
        const depletion = await mainText(page)
        const depletionRead = /não foi importada|sem nada a baixar|Ainda não baixado|Falta refazer|Baixado|Nada a baixar/.test(depletion)
        report(depletionRead, label, 'baixa do dia: o dia da rota real', depletion.slice(0, 160))
        await visit(page, `${path}/reposicao`, 'Reposição')
        const reorder = await mainText(page)
        report(/Avisar por e-mail|Nenhum insumo ainda/.test(reorder), label, 'reposição: lista e aviso da rota real', reorder.slice(0, 160))
        await visit(page, path, 'Estoque')

        const history = 'estoque: histórico do insumo carrega'
        const rename = `estoque: "Renomear" ${can('manage_tenant') ? 'presente' : 'ausente'}`
        const count = 'estoque: contagem com um campo numérico por insumo'
        const items = await page.$$eval('main ul[aria-label="Insumos"] > li', (rows) => rows.length)
        if (items === 0) {
          for (const check of [history, rename, count]) emit('PULADO', label, check, 'o restaurante não tem insumo cadastrado')
          return
        }
        await page.evaluate(() => document.querySelector('main button[aria-label^="Histórico de "]').click())
        await page.waitForFunction(
          () => {
            const sheet = document.querySelector('[role="dialog"]')
            return sheet && !sheet.querySelector('[aria-busy="true"]')
          },
          { timeout: TIMEOUT },
        )
        const sheet = await page.evaluate(() => {
          const el = document.querySelector('[role="dialog"]')
          return { text: el.innerText.replace(/\s+/g, ' '), rename: [...el.querySelectorAll('button')].some((b) => b.textContent.trim() === 'Renomear') }
        })
        report(/Saldo:/.test(sheet.text) && !/Não foi possível carregar|Acesso negado/.test(sheet.text), label, history, sheet.text.slice(0, 160))
        report(sheet.rename === can('manage_tenant'), label, rename, sheet.rename ? 'apareceu' : 'não apareceu')

        await visit(page, `${path}/contagem`, 'Contar estoque')
        const fields = await page.$$eval('main li input[inputmode="decimal"]', (inputs) => inputs.length)
        report(fields === items, label, count, `${fields} campo(s) para ${items} insumo(s)`)
      })
    }

    // 8. Produtos (Stage 9.1 do backend): a lista da rota real, ou a recusa pela URL.
    if (role !== 'platform_admin') {
      await step('produtos', async () => {
        await visit(page, '/produtos', 'Produtos')
        const text = await mainText(page)
        if (!moduleOn(['inventory', 'ordering'])) {
          report(text.includes('está desligado'), label, 'produtos com o módulo desligado: a tela explica', text.slice(0, 160))
        } else if (can('manage_products')) {
          const live = !/Prévia|em desenvolvimento|Acesso negado|Não foi possível carregar/.test(text)
          report(live && (await hasButton(page, 'Novo produto')), label, 'produtos: lista da rota real, com "Novo produto", sem selo de prévia', text.slice(0, 160))
          if (!moduleOn('inventory')) return
          const recipe = 'ficha técnica: abre a partir do produto'
          const href = await page.evaluate(() => document.querySelector('main a[aria-label^="Ficha técnica de "]')?.getAttribute('href') ?? null)
          if (!href) {
            emit('PULADO', label, recipe, 'o restaurante não tem produto ativo')
            return
          }
          await visit(page, href, 'Ficha técnica')
          const form = await mainText(page)
          report((await hasButton(page, 'Salvar ficha')) && !/Acesso negado|Não foi possível carregar/.test(form), label, recipe, form.slice(0, 160))
        } else {
          report(text.includes('Acesso negado'), label, 'produtos pela URL: "Acesso negado"', 'não negou')
        }
      })
    }
    // Estoque pela URL: só o RH tem de onde tirar a unidade (do link de Equipe) sem ter o estoque.
    if (!can('manage_stock') && moduleOn('inventory') && navPath(/^\/u\/[^/]+\/equipe$/)) {
      await step('estoque pela URL', async () => {
        await visit(page, navPath(/^\/u\/[^/]+\/equipe$/).replace(/equipe$/, 'estoque'), 'Estoque')
        report((await mainText(page)).includes('Acesso negado'), label, 'estoque pela URL: "Acesso negado"', 'não negou')
      })
    }

    // Mesas, QR codes e cozinha (Stage 11.1): lê, não abre mesa nem lança nada (`table-orders.mjs` grava).
    if (can('operate_ordering')) {
      await step('mesas e cozinha', async () => {
        const path = navPath(/^\/u\/[^/]+\/mesas$/)
        if (!path) throw new Error('sem link de Mesas no menu ("Pedidos em mesa" desligado em Configurações → Módulos?)')
        const broken = /Prévia|em desenvolvimento|Acesso negado|Não foi possível carregar|está desligado/
        await visit(page, path, 'Mesas')
        const tables = await mainText(page)
        report(!broken.test(tables), label, 'mesas: lista da rota real, sem selo de prévia', tables.slice(0, 160))
        const present = await hasButton(page, 'Nova mesa')
        report(present === can('manage_tables'), label, `mesas: "Nova mesa" ${can('manage_tables') ? 'presente' : 'ausente'}`, present ? 'apareceu' : 'não apareceu')
        await visit(page, `${path}/qr-codes`, 'QR codes das mesas')
        const codes = await mainText(page)
        report(codes.includes('Acesso negado') !== can('manage_tables'), label, `QR codes pela URL: ${can('manage_tables') ? 'abre' : '"Acesso negado"'}`, codes.slice(0, 160))
        await visit(page, navPath(/^\/u\/[^/]+\/cozinha$/), 'Cozinha')
        const kitchen = await mainText(page)
        report(!broken.test(kitchen) && /Atualizada às \d\d:\d\d/.test(kitchen), label, 'cozinha: fila da rota real, com a hora da leitura', kitchen.slice(0, 160))
      })
    }

    // Vendas (Stage 10.1 do backend): o mês, um dia aberto e a tela de importar; não envia arquivo.
    if (can('manage_sales') && tenantUnitRole(role)) {
      await step('vendas', async () => {
        const path = navPath(/^\/u\/[^/]+\/vendas$/)
        if (!path) throw new Error('sem link de Vendas no menu (módulo Vendas desligado?)')
        await visit(page, path, 'Vendas')
        const text = await mainText(page)
        const rows = await page.$$eval('main ul[aria-label="Dias do mês"] > li', (items) => items.length)
        report(rows > 0 && text.includes('Total do mês') && (await hasButton(page, 'Sincronizar')), label, 'vendas: dias do mês da rota real, com "Sincronizar"', text.slice(0, 160))
        if (rows > 0) {
          await page.evaluate(() => document.querySelector('main ul[aria-label="Dias do mês"] button').click())
          await page.waitForFunction(
            () => {
              const sheet = document.querySelector('[role="dialog"]')
              return sheet && !sheet.querySelector('[aria-busy="true"]')
            },
            { timeout: TIMEOUT },
          )
          const day = await page.evaluate(() => document.querySelector('[role="dialog"]').innerText.replace(/\s+/g, ' '))
          report(/Dia não importado|Sem venda neste dia|em \d+ produto/.test(day), label, 'vendas: o dia abre', day.slice(0, 160))
        }
        await visit(page, `${path}/importar`, 'Importar vendas')
        const ready = (await hasButton(page, 'Baixar modelo')) && (await page.$('main input[type="file"]')) !== null
        report(ready, label, 'vendas: importar oferece o modelo e o campo de arquivo', (await mainText(page)).slice(0, 160))
      })
    }
    // Vendas pela URL: o faturamento é negado ao RH.
    if (!can('manage_sales') && navPath(/^\/u\/[^/]+\/equipe$/)) {
      await step('vendas pela URL', async () => {
        await visit(page, navPath(/^\/u\/[^/]+\/equipe$/).replace(/equipe$/, 'vendas'), 'Vendas')
        report((await mainText(page)).includes('Acesso negado'), label, 'vendas pela URL: "Acesso negado"', 'não negou')
      })
    }

    // Entregas (Stage 12.1): lê a lista e os entregadores; não digita nem monta nada (`delivery.mjs` grava).
    if (can('manage_deliveries') && tenantUnitRole(role) && navPath(/^\/u\/[^/]+\/entregas$/)) {
      await step('entregas', async () => {
        const path = navPath(/^\/u\/[^/]+\/entregas$/)
        await visit(page, path, 'Entregas')
        const text = await mainText(page)
        report(/Hoje, .*Saídas.*Todas/.test(text) && (await hasButton(page, 'Nova entrega')), label, 'entregas: o dia de hoje da rota real, com "Nova entrega"', text.slice(0, 160))
        await visit(page, `${path}/entregadores`, 'Entregadores')
        report(await hasButton(page, 'Novo entregador'), label, 'entregas: cadastro de entregadores', (await mainText(page)).slice(0, 160))
      })
    }
    // Entregas pela URL: o dado do cliente é negado ao RH.
    if (!can('manage_deliveries') && moduleOn('delivery') && navPath(/^\/u\/[^/]+\/equipe$/)) {
      await step('entregas pela URL', async () => {
        await visit(page, navPath(/^\/u\/[^/]+\/equipe$/).replace(/equipe$/, 'entregas'), 'Entregas')
        report((await mainText(page)).includes('Acesso negado'), label, 'entregas pela URL: "Acesso negado"', 'não negou')
      })
    }

    // Ligação com o Eyemobile (Stage 10.3 do backend): só o dono; não grava nem apaga chave.
    if (role !== 'platform_admin') {
      await step('eyemobile', async () => {
        await visit(page, '/configuracoes/eyemobile', null)
        const text = await settingsText(page)
        if (can('manage_pos_connection')) {
          report(text.includes('Chaves do Eyemobile') && text.includes('Loja de cada unidade'), label, 'eyemobile: chaves e lojas da rota real', text.slice(0, 160))
        } else {
          report(text.includes('Acesso negado'), label, 'eyemobile pela URL: "Acesso negado"', 'não negou')
        }
      })
    }

    // Ponto (Stage 7.5 do backend): o relatório da semana e as pessoas do relógio; não sincroniza nem liga ninguém.
    if (can('manage_attendance') && tenantUnitRole(role) && moduleOn('timeclock')) {
      await step('ponto', async () => {
        const path = navPath(/^\/u\/[^/]+\/ponto$/)
        if (!path) throw new Error('sem link de Ponto no menu')
        const broken = /em desenvolvimento|Acesso negado|Não foi possível carregar/
        await visit(page, path, 'Ponto')
        const text = await mainText(page)
        const state = /Sem relógio de ponto nesta unidade|Nenhuma marcação importada ainda|Nada para comparar nesta semana|Horas realizadas/
        report(!broken.test(text) && state.test(text), label, 'ponto: semana da rota real, ou o que falta para ela aparecer', text.slice(0, 160))
        const hasClock = !text.includes('Sem relógio de ponto nesta unidade')
        const present = await hasButton(page, 'Sincronizar com o Control iD')
        report(present === hasClock, label, `ponto: "Sincronizar" ${hasClock ? 'presente' : 'ausente, sem relógio na unidade'}`, present ? 'apareceu' : 'não apareceu')
        // Com relógio, a lista de pessoas vai ao serviço do fabricante: o roteiro não a abre.
        if (hasClock) emit('PULADO', label, 'pessoas do relógio', 'a unidade tem relógio, e a lista iria ao serviço real')
        else {
          await visit(page, `${path}/pessoas`, 'Pessoas do relógio')
          const people = await mainText(page)
          report(/Ninguém do relógio para ligar|Já ligadas/.test(people), label, 'pessoas do relógio: lista vazia explicada, ou só as ligações antigas', people.slice(0, 160))
        }
      })
    }
    // Hub (Stage 8.2 do backend): a unidade em foco e a Unidade Geral, ou a recusa pela URL.
    if (role !== 'platform_admin' && moduleOn('hub')) {
      await step('hub', async () => {
        await visit(page, '/hub', 'Hub de análise')
        const text = await mainText(page)
        if (!can('view_hub')) {
          report(text.includes('Acesso negado'), label, 'hub pela URL: "Acesso negado"', 'não negou')
          return
        }
        const live = (t) => /Cobertura da demanda|Nenhuma escala no período/.test(t) && !/em desenvolvimento|Acesso negado|Não foi possível carregar/.test(t)
        report(live(text), label, 'hub: painéis da unidade, da rota real', text.slice(0, 160))
        await visit(page, '/hub?unidade=geral', 'Hub de análise')
        const general = await mainText(page)
        report(live(general), label, 'hub: Unidade Geral', general.slice(0, 160))
      })
    }
    // Tolerâncias do ponto: só o dono as lê; não grava.
    if (role !== 'platform_admin' && moduleOn('timeclock')) {
      await step('tolerâncias do ponto', async () => {
        await visit(page, '/configuracoes/ponto', null)
        const text = await settingsText(page)
        if (can('manage_tenant')) report(text.includes('Tolerâncias do ponto'), label, 'tolerâncias do ponto: rota real', text.slice(0, 160))
        else report(text.includes('Acesso negado'), label, 'tolerâncias pela URL: "Acesso negado"', 'não negou')
      })
    }

    // 9. Minha escala: o admin da plataforma não tem escala própria.
    await step('minha escala', async () => {
      await visit(page, '/minha-escala', 'Minha escala')
      const text = await mainText(page)
      const denied = text.includes('Acesso negado')
      const expected = role !== 'platform_admin' && can('view_own_schedule')
      if (expected) {
        report(!denied && !text.includes('Não foi possível carregar'), label, 'minha escala carrega', text.slice(0, 160))
      } else {
        report(denied, label, 'minha escala: "Acesso negado"', 'não negou')
      }
    })

    // 10. Restaurantes da plataforma: só o admin.
    await step('restaurantes', async () => {
      await visit(page, '/plataforma/restaurantes', 'Restaurantes')
      const text = await mainText(page)
      const restricted = text.includes('Área restrita')
      const expected = can('manage_platform')
      const broken = /Prévia|em desenvolvimento|Não foi possível carregar/.test(text)
      report(restricted !== expected && !broken, label, `restaurantes: ${expected ? 'lista da rota real' : '"Área restrita"'}`, text.slice(0, 160))
    })

    // Assinaturas da plataforma (GET /platform/subscriptions): só o admin. Não marca pagamento.
    await step('assinaturas', async () => {
      await visit(page, '/plataforma/assinaturas', 'Assinaturas')
      const text = await mainText(page)
      if (can('manage_platform')) {
        const rows = await page.$$eval('main ul[aria-label="Assinaturas"] > li', (items) => items.length)
        const loaded = rows > 0 || text.includes('Nenhum restaurante cadastrado')
        report(loaded && !/Não foi possível carregar/.test(text), label, `assinaturas: ${rows} restaurante(s) da rota real`, text.slice(0, 160))
      } else {
        report(text.includes('Área restrita'), label, 'assinaturas: "Área restrita"', 'não restringiu')
      }
    })

    // 11. Configurações: as seções que o papel vê.
    await step('configurações', async () => {
      await visit(page, '/configuracoes', null)
      const shown = await page.$$eval('nav[aria-label="Seções de configuração"] a', (as) =>
        as.map((a) => a.querySelector('span')?.textContent?.trim() ?? a.textContent.trim()),
      )
      const expected = SETTINGS_SECTIONS.filter((s) => (!s.permission || can(s.permission)) && moduleOn(s.module)).map((s) => s.label)
      const missing = expected.filter((l) => !shown.includes(l))
      const extra = shown.filter((l) => !expected.includes(l))
      const ok = missing.length === 0 && extra.length === 0
      reportInfo(ok, label, 'configurações mostram só as seções do papel', ok ? `[${shown.join(', ')}]` : [missing.length && `faltam ${missing.join(', ')}`, extra.length && `sobram ${extra.join(', ')}`].filter(Boolean).join('; '))
    })

    // 12. Seção negada aberta pela URL: a tela recusa, não só esconde o link.
    const denied = role === 'owner' ? null : SETTINGS_SECTIONS.find((s) => s.permission && !can(s.permission) && ['unidades', 'usuarios'].includes(s.path))
    if (denied) {
      await step('configurações pela URL', async () => {
        await visit(page, `/configuracoes/${denied.path}`, null)
        const text = await mainText(page)
        report(text.includes('Acesso negado'), label, `configurações › ${denied.label} pela URL: "Acesso negado"`, 'não negou')
      })
    }

    // 13. Usuários (GET /users, issue #328 do backend): a lista vem da rota real e a própria conta
    // aparece sem o botão de editar.
    if (can('view_users')) {
      await step('usuários', async () => {
        await visit(page, '/configuracoes/usuarios', null)
        const text = await settingsText(page)
        const live = !/Prévia|em desenvolvimento|Acesso negado|Não foi possível carregar/.test(text)
        report(live && (await hasButton(page, 'Novo usuário')), label, 'usuários: lista da rota real, sem selo de prévia', text.slice(0, 160))
        const own = await page.evaluate((e) => {
          const row = [...document.querySelectorAll('main tr')].find((tr) => tr.textContent.includes(e))
          return row ? { text: row.textContent, editable: Boolean(row.querySelector('button')) } : null
        }, email.trim().toLowerCase())
        report(own !== null && own.text.includes('Você') && !own.editable, label, 'usuários: a própria conta aparece e não é editável', own ? own.text : 'a própria conta não está na lista')
        // Desativar conta (issue #259 do backend): dono e RH, nunca o gerente. Confere só a oferta.
        const offered = await page.$$eval('main button', (buttons) => buttons.some((b) => /^(Desativar|Reativar) conta de /.test(b.getAttribute('aria-label') ?? '')))
        const editable = await page.$$eval('main tr button', (buttons) => buttons.length > 0)
        const expected = can('deactivate_users')
        const check = `usuários: "Desativar" ${expected ? 'presente' : 'ausente'}`
        if (expected && !editable) emit('PULADO', label, check, 'nenhuma outra conta ao alcance deste papel')
        else report(offered === expected, label, check, offered ? 'apareceu' : 'não apareceu')
      })
    }

    // 14. Unidades: só o dono; renomear e trocar o fuso oferecidos (issues #451 e #236 do backend).
    if (can('manage_tenant')) {
      await step('unidades', async () => {
        await visit(page, '/configuracoes/unidades', null)
        const text = await settingsText(page)
        const live = !/Prévia|em desenvolvimento|ainda não disponível|Não foi possível carregar/.test(text)
        const offered = text.includes('Renomear') && text.includes('Trocar fuso')
        report(live && offered, label, 'unidades: "Renomear" e "Trocar fuso" presentes, sem selo de prévia', text.slice(0, 160))
      })
    }

    // Módulos (GET /module-settings, Stage 13.6 do backend): só o dono abre, e as chaves mostram o que
    // o servidor diz. Não liga nem desliga nada.
    if (can('manage_tenant')) {
      await step('módulos', async () => {
        await visit(page, '/configuracoes/modulos', null)
        const text = await settingsText(page)
        const switches = await page.$$eval('main [role="switch"]', (els) => els.map((el) => el.getAttribute('aria-checked') === 'true'))
        const onServer = Object.values(modules ?? {}).filter(Boolean).length
        const live = !/Acesso negado|Não foi possível carregar/.test(text) && text.includes('Vale para todos do restaurante')
        report(live && switches.length > 0, label, 'módulos: lista da rota real', text.slice(0, 160))
        if (args.demo) return
        const on = switches.filter(Boolean).length
        report(on === onServer, label, 'módulos: as chaves ligadas são as do servidor', `${on} na tela, ${onServer} no servidor`)
      })
    }

    // Assinatura (GET /subscription, Stage 13.2 do backend): só o dono. O aviso no topo das outras telas
    // aparece quando o servidor diz que o restaurante só consulta, ou vai passar a só consultar. Não pede
    // cobrança nenhuma: isso fala com o provedor de pagamento.
    if (can('manage_tenant')) {
      await step('assinatura', async () => {
        await visit(page, '/funcoes', 'Funções')
        const banner = Boolean(await page.$('[role="region"][aria-label="Situação da assinatura"]'))
        if (args.demo) report(!banner, label, 'assinatura em dia: sem aviso no topo', 'mostrou o aviso')
        else {
          if (!subscription) throw new Error('a tela não leu GET /subscription')
          const due = ['overdue', 'suspended', 'cancelled'].includes(subscription.status) || subscription.read_only_from !== null
          report(banner === due, label, `assinatura ${subscription.status}: aviso no topo ${due ? 'presente' : 'ausente'}`, banner ? 'apareceu' : 'não apareceu')
        }
        await visit(page, '/configuracoes/assinatura', null)
        const text = await settingsText(page)
        const live = text.includes('Assinatura do Restaurant Hub') && text.includes('Próximo período') && !/Acesso negado|Não foi possível carregar/.test(text)
        report(live, label, 'assinatura: situação e próximo período da rota real', text.slice(0, 160))
        const payable = args.demo || Number(subscription.monthly_amount ?? 0) > 0
        report((await hasButton(page, 'Pagar o próximo período')) === payable, label, `assinatura: "Pagar o próximo período" ${payable ? 'presente' : 'ausente, sem valor a cobrar'}`, text.slice(0, 160))
      })
    }

    // 15. Configuração da escala (GET/PUT /scheduling-settings, Stage 4.8 + issue #319 do backend):
    // todo papel do restaurante lê (`view_schedule_settings`) e só o dono grava. O dono a abre
    // editável; gerente, RH e funcionária, em somente leitura, sem o botão de salvar (o passo 17
    // pega o 403 se a SPA pedir o que o papel não alcança).
    if (role !== 'platform_admin') {
      await step('configuração da escala', async () => {
        await visit(page, '/configuracoes/escala', null)
        const text = await mainText(page)
        if (text.includes('Recurso em desenvolvimento')) throw new Error('a rota aparece como prevista; a SPA não está ligada à Stage 4.8')
        if (/Acesso negado|Não foi possível carregar/.test(text)) throw new Error(`configuração da escala com erro: ${text.slice(0, 120)}`)
        const loaded = text.includes('Calendário operacional') && text.includes('Validações da escala')
        report(loaded, label, 'configuração da escala carrega da rota real', text.slice(0, 160))
        const editable = await hasButton(page, 'Salvar configuração')
        if (can('manage_schedule_settings')) {
          report(editable, label, 'configuração da escala: editável ("Salvar configuração")', 'sem o botão de salvar')
        } else {
          const readOnly = text.includes('Somente leitura') && !editable
          report(readOnly, label, 'configuração da escala: somente leitura, sem "Salvar configuração"', editable ? 'com o botão de salvar' : 'sem o aviso "Somente leitura"')
        }
      })
    }

    // 16. Sistema e API: a verificação chama o `GET /health` do servidor (issue #329 do backend).
    await step('sistema', async () => {
      await visit(page, '/configuracoes/sistema', null)
      if (args.demo) return // a demonstração não tem servidor para verificar
      await clickButton(page, 'Verificar o servidor')
      await page.waitForFunction(() => /Servidor no ar|O servidor não respondeu/.test(document.querySelector('main').innerText), { timeout: TIMEOUT })
      const text = await settingsText(page)
      report(text.includes('O servidor e o banco de dados estão respondendo'), label, 'sistema: servidor e banco respondendo', text.slice(0, 200))
    })

    // 17. Sessão inteira: nenhum 403 da API e console limpo.
    const forbidden = apiResponses.filter((r) => r.status === 403)
    reportInfo(
      forbidden.length === 0,
      label,
      'nenhuma resposta 403 da API na sessão',
      forbidden.length ? forbidden.map((r) => new URL(r.url).pathname).join(', ') : `${apiResponses.length} resposta(s) da API${args.demo ? ' (o modo demonstração não usa HTTP)' : ''}`,
    )
    report(consoleErrors.length === 0, label, 'console sem erro', consoleErrors.slice(0, 3).join(' | '))
  } finally {
    await context.close()
  }
}

/** Telas do cadastro público, sem login. Não envia nada: um cadastro de verdade cria restaurante e gasta o limite de tentativas. */
async function runAnonymous() {
  const label = 'anônimo'
  const context = await browser.createBrowserContext()
  const page = await context.newPage()
  const open = async (path) => {
    await page.goto(`${SPA}${path}`, { waitUntil: 'domcontentloaded' })
    await page.waitForSelector('main h1', { timeout: TIMEOUT })
    return { title: await h1Text(page), text: await mainText(page) }
  }
  try {
    await open('/login')
    // O login e o cadastro perguntam ao servidor se ele está aberto: a tela só se decide com a resposta.
    const offered = Boolean(await page.waitForSelector('main a[href="/cadastro"]', { timeout: 5_000 }).catch(() => null))
    await open('/cadastro')
    await page.waitForSelector('main [aria-busy="true"]', { hidden: true, timeout: TIMEOUT })
    const signup = { title: await h1Text(page) }
    const expected = offered ? 'Cadastre seu restaurante' : 'O cadastro não está aberto'
    report(signup.title === expected, label, `cadastro ${offered ? 'aberto' : 'fechado'}: o login e a tela concordam`, `a tela diz "${signup.title}"`)
    const terms = await open('/termos')
    report(terms.title === 'Termos de uso', label, 'termos de uso têm página', terms.title)
    const confirm = await open('/confirmar-cadastro')
    report(confirm.title === 'Link inválido ou vencido', label, 'confirmar cadastro sem token: explica', confirm.title)
  } catch (error) {
    report(false, label, 'telas do cadastro público', error.message.split('\n')[0])
  } finally {
    await context.close()
  }
}

try {
  await runAnonymous()
  for (const account of ACCOUNTS) {
    if (!account.email) {
      emit('PULADO', account.label, `papel ${account.role}`, `${account.env} não definida`)
      continue
    }
    await runAccount(account)
  }
} finally {
  await browser.close()
}

const summary = `${tally.OK} OK · ${tally.FALHOU} FALHOU · ${tally.PULADO} PULADO`
console.log(summary)
writeLog([summary])
process.exit(tally.FALHOU ? 1 : 0)
