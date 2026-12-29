#!/usr/bin/env node
/**
 * Roteiro LIVE da página do cliente na mesa (Stage 11.2): a equipe age pela API e o cliente usa um celular
 * de 375 px, sem conta, do QR code até a conta encerrada. No fim, a edição do cardápio pela tela da equipe.
 *
 * ESTE GRAVA: um produto, uma mesa (desativada no fim) e pedidos (cancelados no fim). Liga "Pedidos em
 * mesa" e o devolve como estava. Rode num restaurante de teste.
 *
 * Uso (variáveis: `scripts/live-smoke/README.md`):
 *   LIVE_PASSWORD=… LIVE_OWNER=dono@… node scripts/live-smoke/table-page.mjs --out <arquivo>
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
/** A página relê os pedidos a cada 15 s: o que depende da releitura espera mais que isso. */
const POLL = TIMEOUT + 15_000
const { LIVE_PASSWORD: PASSWORD, LIVE_OWNER: OWNER } = process.env

const lines = []
let failures = 0
function emit(status, check, detail = '') {
  if (status === 'FALHOU') failures += 1
  const line = `${status.padEnd(7)} ${check}${detail ? ` — ${detail}` : ''}`
  lines.push(line)
  console.log(line)
}
const finish = (code) => {
  if (args.out) writeFileSync(args.out, [...lines, ''].join('\n'))
  process.exit(code)
}
const fatal = (message) => {
  emit('ERRO', message)
  finish(2)
}

emit('', `live-smoke table-page — SPA ${SPA} · API ${API} · ${new Date().toISOString()}`)
if (!PASSWORD || !OWNER) fatal('faltam LIVE_PASSWORD ou LIVE_OWNER')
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

// ── a equipe, pela API ─────────────────────────────────────────────────────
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
/** Liga ou desliga "Pedidos em mesa"; devolve como estava. */
async function setOrdering(ordering) {
  const { modules, version } = await api('GET', '/module-settings')
  if (modules.ordering !== ordering) await api('PUT', '/module-settings', { modules: { ...modules, ordering }, expected_version: version })
  return modules.ordering
}

// ── os navegadores ─────────────────────────────────────────────────────────
const browser = await puppeteer.launch({ executablePath: chrome, headless: true, args: ['--no-first-run', '--no-default-browser-check'] })
const problems = []

/** Um aparelho, com contexto próprio, e as ações pelo que a pessoa lê na tela. */
async function device(viewport) {
  const page = await (await browser.createBrowserContext()).newPage()
  await page.setViewport(viewport)
  const urls = []
  page.on('request', (request) => urls.push(request.url()))
  page.on('pageerror', (error) => problems.push(error.message))
  page.on('console', (message) => {
    // Recusa esperada e a queda de rede provocada aparecem no console do navegador.
    if (message.type() === 'error' && !/Failed to load resource/.test(message.text())) problems.push(message.text())
  })
  const text = () => page.evaluate(() => document.body.innerText.replace(/\s+/g, ' '))
  const must = (pattern, timeout = TIMEOUT) =>
    page
      .waitForFunction((source) => new RegExp(source).test(document.body.innerText.replace(/\s+/g, ' ')), { timeout }, pattern.source)
      .catch(async () => {
        throw new Error(`esperava ${pattern} e a tela diz: ${(await text()).slice(0, 400)}`)
      })
  /** Toca no primeiro botão habilitado cujo nome começa com o texto. */
  const tap = async (name) => {
    const handle = await page.waitForFunction(
      (wanted) => {
        const scope = document.querySelector('[role="dialog"]') ?? document
        return [...scope.querySelectorAll('button')].find((el) => (el.getAttribute('aria-label') ?? el.textContent).trim().startsWith(wanted) && !el.disabled)
      },
      { timeout: TIMEOUT },
      name,
    )
    await handle.evaluate((el) => el.scrollIntoView({ block: 'center' }))
    await handle.click()
  }
  const fits = async () => {
    if (!(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))) throw new Error('a tela rola para o lado')
  }
  const shot = async (name) => args.shots && page.screenshot({ path: join(args.shots, `${name}.png`), fullPage: true })
  return { page, urls, text, must, tap, fits, shot }
}
const step = async (check, run) => {
  try {
    await run()
    emit('OK', check)
  } catch (error) {
    emit('FALHOU', check, error.message.split('\n')[0])
  }
}
const ensure = (condition, message) => {
  if (!condition) throw new Error(message)
}

let restore = async () => {}
try {
  token = (await api('POST', '/auth/login', { email: OWNER, password: PASSWORD })).access_token
  const unitId = (await api('GET', '/me')).units[0]?.id
  if (!unitId) fatal('o restaurante não tem unidade')
  const unit = `/units/${unitId}`
  const stamp = new Date().toISOString().slice(5, 19)
  const product = `Suco ${stamp}`
  const { id: productId } = await api('POST', '/products', { name: product, group: 'Bebidas do roteiro', pos_code: null })
  const priceIt = async (price) => {
    const find = async (offset = 0) => {
      const { items, has_more } = await api('GET', `/menu/items?limit=200&offset=${offset}`)
      return items.find((i) => i.product_id === productId) ?? (has_more ? find(offset + 200) : null)
    }
    const { version } = await find()
    await api('PUT', `/menu/items/${productId}`, { price, description: 'Feito na hora', position: 0, on_menu: true, expected_version: version })
  }
  const soldOut = (sold_out) => api('PUT', `${unit}/menu/${productId}/sold-out`, { sold_out })
  await priceIt('12.50')
  const table = `Roteiro ${stamp}`
  const { table_id: tableId, code } = await api('POST', `${unit}/tables`, { name: table })
  const openTable = async () => (await api('POST', `${unit}/tables/${tableId}/services`)).service_id
  const ordersOf = async (service) => (await api('GET', `${unit}/table-services/${service}`)).orders
  const closeTable = async (service) => {
    for (const { order_id, status, version } of await ordersOf(service)) {
      if (!['delivered', 'cancelled'].includes(status)) await api('PATCH', `${unit}/orders/${order_id}`, { status: 'cancelled', expected_version: version })
    }
    await api('POST', `${unit}/table-services/${service}/close`)
  }
  const wasOn = await setOrdering(false)
  restore = async () => {
    const open = (await api('GET', `${unit}/tables`)).find((t) => t.table_id === tableId)?.open_service
    if (open) await closeTable(open.service_id)
    await api('PATCH', `${unit}/tables/${tableId}`, { active: false })
    await setOrdering(wasOn)
  }

  const phone = await device({ width: 375, height: 740, isMobile: true, hasTouch: true, deviceScaleFactor: 2 })
  const visit = (value) => phone.page.goto(`${SPA}/mesa#${value}`, { waitUntil: 'domcontentloaded' })
  let service = null

  await step('módulo desligado: a página não diz por quê, e a recusa é a de um código inventado', async () => {
    await visit(code)
    await phone.must(/Este QR code não está valendo/)
    const off = await phone.text()
    await setOrdering(true)
    await visit('inventado')
    await phone.page.reload({ waitUntil: 'domcontentloaded' })
    await phone.must(/Este QR code não está valendo/)
    ensure((await phone.text()) === off, 'as duas telas são diferentes')
  })
  await step('mesa fechada: o cardápio aparece, sem pedir', async () => {
    await visit(code)
    await phone.page.reload({ waitUntil: 'domcontentloaded' })
    await phone.must(new RegExp(`${table}.*Para pedir, chame um atendente.*${product} Feito na hora R\\$ 12,50`))
    await phone.fits()
    await phone.shot('mesa-fechada-375')
  })
  await step('a equipe abre a mesa, e a página libera o pedido sozinha', async () => {
    service = await openTable()
    await phone.must(/Seu pedido Toque nos produtos/, POLL)
  })
  await step('monta e envia: a equipe recebe um pedido da mesa', async () => {
    await phone.tap(product)
    await phone.tap(`Mais um: ${product}`)
    await phone.page.type(`[aria-label="Observação: ${product}"]`, 'Sem gelo')
    await phone.fits()
    await phone.shot('pedido-375')
    await phone.tap('Enviar pedido')
    await phone.must(/Pedido enviado à cozinha.*R\$ 25,00/)
    const [order, ...others] = await ordersOf(service)
    ensure(others.length === 0 && order.author_kind === 'table' && order.total === '25.00' && order.items[0].note === 'Sem gelo', JSON.stringify(order))
  })
  await step('a cozinha anda, e o cliente vê o andamento', async () => {
    const [order] = await ordersOf(service)
    await api('PATCH', `${unit}/orders/${order.order_id}`, { status: 'preparing', expected_version: order.version })
    await phone.must(/Último: em preparo/, POLL)
    await phone.shot('acompanhar-375')
  })
  await step('a resposta do envio se perde: recarregar e reenviar não duplica o pedido', async () => {
    await phone.tap(product)
    // O servidor grava, e a resposta não chega ao celular: a requisição segue por fora e aqui é derrubada.
    await phone.page.setRequestInterception(true)
    let lost = 0
    const lose = async (request) => {
      if (request.method() !== 'POST' || !request.url().endsWith('/table-ordering/orders')) return void request.continue()
      const reply = await fetch(request.url(), { method: 'POST', headers: { 'Content-Type': 'application/json', 'Table-Code': code }, body: request.postData() })
      if (reply.status === 201) lost += 1
      await request.abort()
    }
    phone.page.on('request', lose)
    await phone.tap('Enviar pedido')
    await phone.must(/Não deu para confirmar se o pedido chegou/)
    phone.page.off('request', lose)
    await phone.page.setRequestInterception(false)
    ensure(lost === 1, 'o servidor não gravou o primeiro envio')
    await phone.shot('sem-resposta-375')
    await phone.page.reload({ waitUntil: 'domcontentloaded' })
    await phone.tap('Enviar de novo')
    await phone.must(/Pedido enviado à cozinha/)
    const count = (await ordersOf(service)).length
    ensure(count === 2, `a mesa tem ${count} pedidos`)
  })
  await step('sem rede: diz que nada foi enviado', async () => {
    await phone.tap(product)
    await phone.page.setOfflineMode(true)
    await phone.tap('Enviar pedido')
    await phone.must(/Sem conexão: nada foi enviado/)
    await phone.page.setOfflineMode(false)
  })
  await step('o preço muda entre abrir e enviar: aparece antes, e nada sai', async () => {
    await priceIt('14.00')
    await phone.tap('Enviar pedido')
    await phone.must(/O preço mudou: era R\$ 12,50, agora é R\$ 14,00/)
    await phone.shot('preco-mudou-375')
    ensure((await ordersOf(service)).length === 2, 'o pedido saiu')
  })
  await step('esgotou: fica marcado e o envio trava até sair do pedido', async () => {
    await soldOut(true)
    await phone.tap('Enviar pedido')
    await phone.must(/Esgotado agora/)
    await phone.tap(`Tirar ${product}`)
    await phone.must(/Seu pedido Toque nos produtos/)
    await soldOut(false)
  })
  await step('no tablet cabe em pé e deitado', async () => {
    const tablet = await device({ width: 768, height: 1024, hasTouch: true })
    await tablet.page.goto(`${SPA}/mesa#${code}`, { waitUntil: 'domcontentloaded' })
    await tablet.must(new RegExp(`${table}.*Pedidos da mesa`))
    await tablet.fits()
    await tablet.shot('tablet-768')
    await tablet.page.setViewport({ width: 1024, height: 768, hasTouch: true })
    await tablet.fits()
    await tablet.shot('tablet-1024')
  })
  await step('a conta encerra e outro grupo senta: a tela antiga não vê nem pede na conta nova', async () => {
    await closeTable(service)
    service = await openTable()
    await phone.must(/A conta desta mesa foi encerrada/, POLL)
    await phone.shot('encerrada-375')
    await phone.tap('Ver o cardápio de novo')
    await phone.must(/Nenhum pedido ainda/)
  })
  await step('trocar o QR code derruba a página aberta', async () => {
    await api('POST', `${unit}/tables/${tableId}/code`)
    await phone.must(/Este QR code não está valendo/, POLL)
  })
  await step('o código da mesa não vai em URL nenhuma, nem fica guardado no aparelho', async () => {
    ensure(phone.urls.length > 10 && !phone.urls.some((url) => url.split('#')[0].includes(code)), 'o código está numa URL')
    const stored = await phone.page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }, document.title]))
    ensure(!stored.includes(code), 'o código está guardado')
  })

  const staff = await device({ width: 375, height: 812, isMobile: true, hasTouch: true })
  await step('a equipe edita o cardápio e marca o esgotado, em 375 px', async () => {
    await staff.page.goto(`${SPA}/login`, { waitUntil: 'domcontentloaded' })
    await staff.page.waitForSelector('#email', { timeout: TIMEOUT })
    await staff.page.type('#email', OWNER)
    await staff.page.type('#password', PASSWORD)
    await staff.page.click('form button[type="submit"]')
    await staff.page.waitForFunction(() => !location.pathname.startsWith('/login') && document.querySelector('main h1'), { timeout: TIMEOUT })
    await staff.page.goto(`${SPA}/cardapio`, { waitUntil: 'domcontentloaded' })
    await staff.tap(`Editar no cardápio: ${product}`)
    const price = await staff.page.waitForSelector('#menu-price', { timeout: TIMEOUT })
    await price.click({ count: 3 })
    await price.type('15,90')
    await staff.shot('editar-375')
    await staff.tap('Salvar no cardápio')
    await staff.must(new RegExp(`${product}.*R\\$ 15,90`))
    await staff.fits()
    await staff.page.goto(`${SPA}/u/${unitId}/cardapio`, { waitUntil: 'domcontentloaded' })
    await staff.tap(`Esgotado: ${product}`)
    await staff.must(/esgotado nesta unidade/)
    await staff.fits()
    await staff.shot('esgotado-375')
    const offered = (await api('GET', `${unit}/menu`)).groups.flatMap((g) => g.products).find((p) => p.product_id === productId)
    ensure(offered.price === '15.90' && offered.sold_out, JSON.stringify(offered))
  })
  if (problems.length) emit('FALHOU', 'console sem erro inesperado', problems.slice(0, 3).join(' | '))
  else emit('OK', 'console sem erro inesperado')
} catch (error) {
  emit('FALHOU', 'preparação', error.message.split('\n')[0])
} finally {
  await restore().catch((error) => emit('FALHOU', 'desfazer', error.message.split('\n')[0]))
  await browser.close()
}
finish(failures ? 1 : 0)
