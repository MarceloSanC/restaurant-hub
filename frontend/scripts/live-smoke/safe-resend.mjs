#!/usr/bin/env node
/**
 * Roteiro LIVE do envio repetido (issue #438), no celular de 375 px: a resposta da entrada, da perda e do
 * pedido da equipe se perde depois de o servidor gravar, e repetir não lança em dobro. Confere também o
 * motivo da nota recusada, o cadastro oferecido no login e, por último, o limite de tentativas.
 *
 * ESTE GRAVA: um insumo com lançamentos, um produto, uma mesa e um pedido (cancelado no fim, com a mesa
 * desativada). Liga "Pedidos em mesa" e o devolve como estava. Rode num restaurante de teste.
 *
 * Uso (variáveis: `scripts/live-smoke/README.md`):
 *   LIVE_PASSWORD=… LIVE_OWNER=dono@… node scripts/live-smoke/safe-resend.mjs --out <arquivo>
 *
 * Exit codes: 0 nenhuma verificação falhou · 1 alguma falhou · 2 erro de ambiente
 */
import { existsSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { parseArgs } from 'node:util'
import puppeteer from 'puppeteer-core'
import { nfeXml } from '../../src/test/nfe.ts'

const { values: args } = parseArgs({ options: { out: { type: 'string' }, shots: { type: 'string' } } })
const SPA = (process.env.SPA_URL ?? 'http://localhost:5173').replace(/\/$/, '')
const API = `${(process.env.API_URL ?? 'http://localhost:8000').replace(/\/$/, '')}/api/v1`
const TIMEOUT = Number(process.env.LIVE_TIMEOUT_MS ?? 15000)
const { LIVE_PASSWORD: PASSWORD, LIVE_OWNER: OWNER } = process.env

const folder = mkdtempSync(join(tmpdir(), 'nfe-ficticia-'))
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

emit('', `live-smoke safe-resend — SPA ${SPA} · API ${API} · ${new Date().toISOString()}`)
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

/** A próxima resposta deste envio se perde: o servidor grava, e o navegador vê a rede cair. */
async function loseAnswer(page, path) {
  const cdp = await page.createCDPSession()
  await cdp.send('Fetch.enable', { patterns: [{ urlPattern: `*${path}`, requestStage: 'Response' }] })
  let lost = false
  cdp.on('Fetch.requestPaused', ({ requestId, request }) => {
    if (request.method !== 'POST' || lost) return void cdp.send('Fetch.continueRequest', { requestId })
    lost = true
    return void cdp.send('Fetch.failRequest', { requestId, errorReason: 'ConnectionReset' })
  })
  return () => cdp.detach()
}

let restore = async () => {}
try {
  token = (await api('POST', '/auth/login', { email: OWNER, password: PASSWORD })).access_token
  const unitId = (await api('GET', '/me')).units[0]?.id
  if (!unitId) fatal('o restaurante não tem unidade')
  const unit = `/units/${unitId}`
  const stamp = new Date().toISOString().slice(5, 19)
  const { page, must, tap, fits, shot } = await device({ width: 375, height: 812, isMobile: true, hasTouch: true })
  const type = async (selector, value) => {
    await page.waitForSelector(selector, { timeout: TIMEOUT })
    await page.type(selector, value)
  }
  const login = async (password) => {
    for (const [selector, value] of [['#email', OWNER], ['#password', password]]) {
      await page.$eval(selector, (el) => el.select())
      await page.type(selector, value)
    }
    await tap('Entrar')
  }

  await step('o login oferece o cadastro como o servidor diz, e a tela mostra a versão dos termos', async () => {
    const { is_open: open, terms_version: version } = await api('GET', '/signups/availability')
    await page.goto(`${SPA}/login`)
    if (!open) return
    await must(/Cadastre seu restaurante/)
    await page.goto(`${SPA}/cadastro`)
    await must(new RegExp(`versão ${version}`))
  })

  await page.goto(`${SPA}/login`)
  await page.waitForSelector('#email', { timeout: TIMEOUT })
  await login(PASSWORD)
  await page.waitForFunction(() => location.pathname !== '/login', { timeout: TIMEOUT })

  const ingredient = `Insumo ${stamp}`
  const { ingredient_id: ingredientId } = await api('POST', `${unit}/ingredients`, { name: ingredient, measure: 'kg' })
  const entries = () => api('GET', `${unit}/stock/${ingredientId}/entries`)
  for (const [title, route, submit, count] of [
    ['Entrada', 'receipts', 'Lançar entrada', 1],
    ['Perda', 'losses', 'Lançar perda', 2],
  ]) {
    await step(`${title.toLowerCase()} com a resposta perdida: repetir no mesmo diálogo grava uma vez só`, async () => {
      await page.goto(`${SPA}/u/${unitId}/estoque`)
      await tap(`${title}: ${ingredient}`)
      await type('#stock-quantity', '5')
      const release = await loseAnswer(page, `/${route}`)
      await tap(submit)
      await must(/o mesmo envio não conta duas vezes/)
      await fits()
      await shot(route)
      ensure((await entries()).length === count, 'o servidor não gravou o primeiro envio')
      await tap(submit)
      await page.waitForSelector('[role="dialog"]', { hidden: true, timeout: TIMEOUT })
      await release()
      ensure((await entries()).length === count, `há ${(await entries()).length} lançamentos`)
    })
  }

  const before = await setOrdering(true)
  restore = () => setOrdering(before)
  const product = `Suco ${stamp}`
  const { id: productId } = await api('POST', '/products', { name: product, group: null, pos_code: null })
  await api('PUT', `/menu/items/${productId}`, { price: '12.50', description: null, position: 0, on_menu: true, expected_version: 0 })
  const { table_id: tableId } = await api('POST', `${unit}/tables`, { name: `Roteiro ${stamp}` })
  const { service_id: serviceId } = await api('POST', `${unit}/tables/${tableId}/services`)
  const service = () => api('GET', `${unit}/table-services/${serviceId}`)
  await step('pedido com a resposta perdida: reenviar não o dobra, mesmo com o produto esgotado depois', async () => {
    await page.goto(`${SPA}/u/${unitId}/mesas/atendimento/${serviceId}/novo-pedido`)
    await tap(product)
    const release = await loseAnswer(page, '/orders')
    await tap('Enviar à cozinha')
    await must(/o mesmo pedido não entra duas vezes/)
    await fits()
    await shot('orders')
    ensure((await service()).orders.length === 1, 'o servidor não gravou o primeiro envio')
    await api('PUT', `${unit}/menu/${productId}/sold-out`, { sold_out: true })
    await tap('Enviar à cozinha')
    await page.waitForFunction(() => !location.pathname.endsWith('/novo-pedido'), { timeout: TIMEOUT })
    await release()
    ensure((await service()).orders.length === 1, `há ${(await service()).orders.length} pedidos`)
  })
  for (const { order_id: id, version: seen } of (await service()).orders) {
    await api('PATCH', `${unit}/orders/${id}`, { status: 'cancelled', expected_version: seen })
  }
  await api('POST', `${unit}/table-services/${serviceId}/close`)
  await api('PATCH', `${unit}/tables/${tableId}`, { active: false })

  await step('nota recusada: diz o motivo que o servidor mandou', async () => {
    for (const [options, reason] of [
      [{ status: '101' }, /foi cancelada pelo fornecedor/],
      [{ purpose: '4' }, /é de devolução, não de compra/],
      [null, /o PDF \(DANFE\) e o aviso de cancelamento não servem/],
    ]) {
      await page.goto(`${SPA}/u/${unitId}/estoque/notas/nova`)
      const input = await page.waitForSelector('#invoice-file', { timeout: TIMEOUT })
      const file = join(folder, 'nota.xml')
      writeFileSync(file, options ? nfeXml([{}], options) : '%PDF-1.7')
      await input.uploadFile(file)
      await must(reason)
    }
  })

  // Por último: tranca o login deste endereço por até um minuto.
  await step('login demais no mesmo minuto: diz quanto esperar, e não que a senha está errada', async () => {
    await page.evaluate(() => localStorage.clear())
    await page.goto(`${SPA}/login`)
    for (let i = 0; i < 25; i++) {
      await fetch(`${API}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: OWNER, password: 'errada' }),
      })
    }
    await page.waitForSelector('#email', { timeout: TIMEOUT })
    await login(PASSWORD)
    await must(/Foram muitas tentativas de entrar\. Espere (um minuto|\d+ segundos?) antes/)
    await fits()
    await shot('login')
    emit('', 'a espera mostrada', (await page.$eval('[role="alert"]', (el) => el.textContent)) ?? '')
  })
  if (problems.length > 0) emit('FALHOU', 'console sem erro', problems.slice(0, 3).join(' | '))
} catch (error) {
  emit('FALHOU', 'preparo do roteiro', error.message.split('\n')[0])
} finally {
  await restore().catch((error) => emit('FALHOU', 'devolver os módulos como estavam', error.message))
  await browser.close()
}
finish(failures > 0 ? 1 : 0)
