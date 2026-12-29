#!/usr/bin/env node
/**
 * Roteiro LIVE de mesas, pedidos e cozinha (Stage 11.1): duas pessoas ao mesmo tempo, cada uma no seu
 * navegador, do módulo desligado até a mesa encerrada.
 *
 * Ao contrário do `roles.mjs`, ESTE GRAVA: liga "Pedidos em mesa", cadastra um produto com preço se o
 * cardápio estiver vazio e cria uma mesa, que fica desativada no fim. Rode num restaurante de teste.
 *
 * Uso (variáveis: `scripts/live-smoke/README.md`):
 *   LIVE_PASSWORD=… LIVE_OWNER=dono@… LIVE_EMPLOYEE=func@… node scripts/live-smoke/table-orders.mjs --out <arquivo>
 *
 * Exit codes: 0 nenhuma verificação falhou · 1 alguma falhou · 2 erro de ambiente
 */
import { existsSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { parseArgs } from 'node:util'
import puppeteer from 'puppeteer-core'

const { values: args } = parseArgs({ options: { out: { type: 'string' }, shots: { type: 'string' } } })
const SPA = (process.env.SPA_URL ?? 'http://localhost:5173').replace(/\/$/, '')
const API = `${(process.env.API_URL ?? 'http://localhost:8000').replace(/\/$/, '')}/api/v1`
const TIMEOUT = Number(process.env.LIVE_TIMEOUT_MS ?? 15000)
const { LIVE_PASSWORD: PASSWORD, LIVE_OWNER: OWNER, LIVE_EMPLOYEE: EMPLOYEE } = process.env

const lines = []
let failures = 0
function emit(status, check, detail = '') {
  if (status === 'FALHOU') failures += 1
  const line = `${status.padEnd(7)} ${check}${detail ? ` — ${detail}` : ''}`
  lines.push(line)
  console.log(line)
}
const report = (ok, check, detail = '') => emit(ok ? 'OK' : 'FALHOU', check, ok ? '' : detail)
const finish = (code) => {
  if (args.out) writeFileSync(args.out, [...lines, ''].join('\n'))
  process.exit(code)
}
const fatal = (message) => {
  emit('ERRO', message)
  finish(2)
}

lines.push(`live-smoke table-orders — SPA ${SPA} · API ${API} · ${new Date().toISOString()}`)
console.log(lines[0])
if (!PASSWORD || !OWNER || !EMPLOYEE) fatal('faltam LIVE_PASSWORD, LIVE_OWNER ou LIVE_EMPLOYEE')
const chrome = [
  process.env.CHROME_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome',
  '/usr/bin/google-chrome-stable',
  '/usr/bin/chromium',
].find((path) => path && existsSync(path))
if (!chrome) fatal('Chrome não encontrado; informe CHROME_PATH')
if (!(await fetch(SPA).catch(() => null))?.ok) fatal(`a SPA não respondeu em ${SPA}`)

// ── API, para preparar e conferir ──────────────────────────────────────────
let token = null
async function api(method, path, body) {
  const response = await fetch(`${API}${path}`, {
    method,
    headers: { 'Content-Type': 'application/json', ...(token && { Authorization: `Bearer ${token}` }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const text = await response.text()
  if (!response.ok) throw new Error(`${method} ${path} → ${response.status} ${text.slice(0, 160)}`)
  return text ? JSON.parse(text) : null
}
async function setOrdering(ordering) {
  const { modules, version } = await api('GET', '/module-settings')
  if (modules.ordering !== ordering) await api('PUT', '/module-settings', { modules: { ...modules, ordering }, expected_version: version })
}

// ── navegador ──────────────────────────────────────────────────────────────
const browser = await puppeteer.launch({ executablePath: chrome, headless: true, args: ['--no-first-run', '--no-default-browser-check'] })
const consoleErrors = []

/** Uma pessoa: contexto próprio, login pela tela e as ações pelo que ela lê. */
async function person(email, viewport) {
  const page = await (await browser.createBrowserContext()).newPage()
  await page.setViewport(viewport)
  page.on('pageerror', (error) => consoleErrors.push(error.message))
  page.on('console', (message) => {
    // Recusa esperada (409) e a queda de rede provocada aparecem no console do navegador.
    if (message.type() === 'error' && !/Failed to load resource|ERR_INTERNET_DISCONNECTED/.test(message.text())) consoleErrors.push(message.text())
  })
  const text = () => page.evaluate(() => document.body.innerText.replace(/\s+/g, ' '))
  const sees = (pattern, timeout = TIMEOUT) =>
    page
      .waitForFunction((source) => new RegExp(source).test(document.body.innerText.replace(/\s+/g, ' ')), { timeout }, pattern)
      .then(() => true)
      .catch(() => false)
  const must = async (pattern) => {
    if (!(await sees(pattern))) throw new Error(`esperava /${pattern}/ e a tela diz: ${(await text()).slice(-400)}`)
  }
  /** Clica no botão, link ou item de menu pelo nome acessível, com o diálogo aberto na frente do resto. */
  const click = async (name) => {
    const handle = await page.waitForFunction(
      (wanted) => {
        const scope = document.querySelector('[role="alertdialog"], [role="dialog"], [role="menu"]') ?? document
        return [...scope.querySelectorAll('button, a, [role="menuitem"]')].find(
          (el) => (el.getAttribute('aria-label') ?? el.textContent.trim()) === wanted && !el.disabled,
        )
      },
      { timeout: TIMEOUT },
      name,
    )
    await handle.evaluate((el) => el.scrollIntoView({ block: 'center' }))
    await handle.click()
  }
  const go = (path) => page.goto(`${SPA}${path}`, { waitUntil: 'domcontentloaded' })
  await go('/login')
  await page.waitForSelector('#email', { timeout: TIMEOUT })
  await page.type('#email', email)
  await page.type('#password', PASSWORD)
  await page.click('form button[type="submit"]')
  await page.waitForFunction(() => !location.pathname.startsWith('/login') && document.querySelector('main h1'), { timeout: TIMEOUT })
  const path = () => page.evaluate(() => location.pathname)
  const fits = () => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  const shot = async (name) => args.shots && page.screenshot({ path: join(args.shots, `${name}.png`), fullPage: true })
  return { page, text, sees, must, click, go, path, fits, shot }
}
const step = async (check, run) => {
  try {
    const detail = await run()
    if (detail === false) report(false, check)
    else report(true, check)
  } catch (error) {
    report(false, check, error.message.split('\n')[0])
  }
}

try {
  token = (await api('POST', '/auth/login', { email: OWNER, password: PASSWORD })).access_token
  const me = await api('GET', '/me')
  // A unidade em que a funcionária atende: é nela que as duas pessoas se encontram.
  const staffToken = (await api('POST', '/auth/login', { email: EMPLOYEE, password: PASSWORD })).access_token
  const staff = await fetch(`${API}/me`, { headers: { Authorization: `Bearer ${staffToken}` } }).then((r) => r.json())
  const unit = me.units.find((u) => u.id === staff.units[0]?.id)
  if (!unit) fatal('a funcionária não tem unidade')
  const base = `/u/${unit.id}`

  await setOrdering(false)
  const { groups } = await api('GET', `/units/${unit.id}/menu`)
  let product = groups.flatMap((g) => g.products).find((p) => !p.sold_out)?.name
  if (!product) {
    const created = await api('POST', '/products', { name: 'Suco do roteiro', group: 'Bebidas', pos_code: null })
    await api('PUT', `/menu/items/${created.id}`, { price: '12.50', description: null, position: 0, on_menu: true, expected_version: 0 })
    product = created.name
  }

  const owner = await person(OWNER, { width: 1360, height: 900 })
  const waiter = await person(EMPLOYEE, { width: 375, height: 812, isMobile: true, hasTouch: true })
  const table = `Roteiro ${new Date().toISOString().slice(5, 19)}`
  let service = null

  await step('módulo desligado: a rota explica e o menu não oferece Mesas', async () => {
    await owner.go(`${base}/mesas`)
    await owner.must('O módulo Pedidos em mesa está desligado')
    return !(await owner.page.$(`nav a[href="${base}/mesas"]`))
  })
  await step('o dono liga o módulo em Configurações, e Mesas aparece no menu', async () => {
    await owner.go('/configuracoes/modulos')
    await owner.page.waitForSelector('#module-table-orders:not([disabled])', { timeout: TIMEOUT })
    await owner.page.click('#module-table-orders')
    // O módulo abre um acesso sem login: a tela pede a confirmação antes de gravar.
    await owner.click('Ligar Pedidos em mesa')
    await owner.page.waitForSelector(`nav a[href="${base}/mesas"]`, { timeout: TIMEOUT })
    return (await api('GET', '/module-settings')).modules.ordering
  })
  await step('o dono cria a mesa, e o nome repetido é recusado com explicação', async () => {
    await owner.go(`${base}/mesas`)
    for (const outcome of ['Abrir mesa', 'Já existe uma mesa com este nome']) {
      await owner.click('Nova mesa')
      await owner.page.waitForSelector('#table-name', { timeout: TIMEOUT })
      await owner.page.type('#table-name', table)
      await owner.click('Criar mesa')
      await owner.must(outcome)
    }
    await owner.click('Cancelar')
    await owner.shot('mesas-1360')
  })
  await step('dois atendentes abrem a mesma mesa: o segundo cai no atendimento do primeiro, com aviso', async () => {
    await waiter.go(`${base}/mesas`)
    await waiter.must(table)
    await owner.click(`Abrir mesa: ${table}`)
    await owner.must('Nenhum pedido ainda')
    service = await owner.path()
    await waiter.click(`Abrir mesa: ${table}`)
    await waiter.must('já estava aberta por outra pessoa da equipe|Nenhum pedido ainda')
    await waiter.page.waitForFunction((p) => location.pathname === p, { timeout: TIMEOUT }, service)
  })
  await step('a funcionária lança o pedido pelo cardápio, no celular de 375 px', async () => {
    await waiter.click('Novo pedido')
    await waiter.must('Buscar no cardápio')
    const add = await waiter.page.waitForFunction(
      (name) => [...document.querySelectorAll('main ul button')].find((b) => b.textContent.includes(name) && !b.disabled),
      { timeout: TIMEOUT },
      product,
    )
    await add.click()
    await add.click()
    await waiter.page.type(`[aria-label="Observação: ${product}"]`, 'Sem gelo')
    await waiter.shot('novo-pedido-375')
    if (!(await waiter.fits())) throw new Error('a tela rola para o lado em 375 px')
    await waiter.click('Enviar à cozinha')
    await waiter.must('Pedido das .* Recebido')
  })
  await step('o dono vê o pedido chegar sem recarregar a página', () => owner.must('Recebido.*Sem gelo'))
  await step('encerrar com pedido pendente diz qual falta', async () => {
    await owner.click('Encerrar mesa')
    await owner.must(`Ainda não dá para encerrar: ${table}.*Falta entregar ou cancelar 1 pedido.*2× ${product}`)
    await owner.shot('encerrar-pendente')
    await owner.click('Ver fila da cozinha')
  })
  await step('cozinha: leva a "em preparo"; o outro aparelho, com a versão velha, recebe aviso e vê o estado atual', async () => {
    await waiter.go(`${base}/cozinha`)
    await waiter.must(table)
    await owner.must(table)
    // Congela a leitura do celular na versão antiga: sem isto, a atualização automática chegaria antes.
    await waiter.page.setRequestInterception(true)
    const freeze = (request) => (request.method() === 'GET' && request.url().endsWith('/kitchen-queue') ? request.abort() : request.continue())
    waiter.page.on('request', freeze)
    await owner.click(`Começar preparo: ${table}`)
    await owner.must('Marcar como pronto')
    const button = await waiter.page.$(`[aria-label="Começar preparo: ${table}"]`)
    if (!button) throw new Error('o celular já tinha a versão nova; nada a conferir')
    const warned = waiter.sees('outra pessoa já tinha mudado este pedido')
    await button.click()
    waiter.page.off('request', freeze)
    await waiter.page.setRequestInterception(false)
    if (!(await warned)) throw new Error('sem o aviso')
    await waiter.must('Em preparo \\(1\\)|Em preparo\\(1\\)')
    await waiter.shot('cozinha-375')
    return waiter.fits()
  })
  await step('sem rede, a cozinha avisa e guarda a fila; com a rede de volta, o aviso some sozinho', async () => {
    await owner.page.setOfflineMode(true)
    await owner.must(`Sem conexão com o servidor.*é a das \\d\\d:\\d\\d.*${table}`)
    await owner.shot('cozinha-sem-rede')
    await owner.page.setOfflineMode(false)
    await owner.must('Atualizada às \\d\\d:\\d\\d')
  })
  await step('tela fixa: sem menu, e o pedido vai a pronto e entregue', async () => {
    await owner.go(`${base}/cozinha/tela-cheia`)
    await owner.click(`Marcar como pronto: ${table}`)
    await owner.must('Marcar como entregue')
    await owner.shot('cozinha-tela-fixa')
    if (await owner.page.$('nav')) throw new Error('o menu aparece')
    await owner.click(`Marcar como entregue: ${table}`)
    await owner.must('Nenhum pedido na fila|Nada para entregar')
  })
  await step('a funcionária encerra a mesa, com a conta', async () => {
    await waiter.go(service)
    await waiter.must('Entregue')
    if (!(await waiter.fits())) throw new Error('a tela rola para o lado em 375 px')
    await waiter.click('Encerrar mesa')
    await waiter.must(`Encerrar ${table}\\?.*A conta fecha em R\\$`)
    await waiter.click('Encerrar mesa')
    await waiter.must('Atendimento encerrado')
  })
  await step('a funcionária não cadastra mesa nem imprime QR code', async () => {
    await waiter.go(`${base}/mesas`)
    await waiter.must(table)
    if (!(await waiter.fits())) throw new Error('a tela rola para o lado em 375 px')
    await waiter.shot('mesas-375')
    if (/Nova mesa|Imprimir QR/.test(await waiter.text())) throw new Error('o cadastro aparece')
    await waiter.go(`${base}/mesas/qr-codes`)
    await waiter.must('Acesso negado')
  })
  await step('trocar o QR code avisa que o impresso para de valer e abre a folha com o novo', async () => {
    const codeOf = async () => (await api('GET', `/units/${unit.id}/tables`)).find((t) => t.name === table).code
    const old = await codeOf()
    await owner.go(`${base}/mesas`)
    await owner.click(`Mais ações: ${table}`)
    await owner.click('Trocar QR code')
    await owner.must('O QR code impresso que está na mesa para de funcionar na hora')
    await owner.click('Trocar QR code')
    const code = await owner.page
      .waitForFunction((before) => document.body.innerText.match(/\/mesa#([\w-]{22})/)?.[1] !== before && document.body.innerText.match(/\/mesa#([\w-]{22})/)?.[1], { timeout: TIMEOUT }, old)
      .then((handle) => handle.jsonValue())
    await owner.shot('qr-code')
    if (args.shots) await (await owner.page.$('[data-print-page] svg')).screenshot({ path: join(args.shots, 'qr-so.png') })
    if (args.shots) await owner.page.pdf({ path: join(args.shots, 'qr-code.pdf'), preferCSSPageSize: true })
    return code === (await codeOf()) && (await owner.text()).includes(`${SPA}/mesa#${code}`)
  })
  await step('desativa a mesa do roteiro', async () => {
    await owner.go(`${base}/mesas`)
    await owner.click(`Mais ações: ${table}`)
    await owner.click('Desativar')
    await owner.click('Desativar mesa')
    await owner.page.waitForSelector(`[aria-label="Reativar ${table}"]`, { timeout: TIMEOUT })
  })
  report(consoleErrors.length === 0, 'console sem erro inesperado', consoleErrors.slice(0, 3).join(' | '))
} catch (error) {
  emit('FALHOU', 'preparação', error.message.split('\n')[0])
} finally {
  await browser.close()
}
finish(failures ? 1 : 0)
