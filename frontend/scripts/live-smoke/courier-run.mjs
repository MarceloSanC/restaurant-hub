#!/usr/bin/env node
/**
 * Roteiro LIVE da página do entregador (Stage 12.2): a saída é montada pela API, e o entregador abre o
 * link num celular de 375 px, sem conta, até a última parada. No meio, o sinal cai e o link é trocado.
 *
 * ESTE GRAVA: um entregador, cinco entregas com clientes inventados e duas saídas. Rode num restaurante
 * de teste.
 *
 * Uso (variáveis: `scripts/live-smoke/README.md`):
 *   LIVE_PASSWORD=… LIVE_OWNER=dono@… node scripts/live-smoke/courier-run.mjs --out <arquivo>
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

emit('', `live-smoke courier-run — SPA ${SPA} · API ${API} · ${new Date().toISOString()}`)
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

const CUSTOMERS = [
  { customer_name: 'Marina Exemplo', address: 'Rua das Acácias, 120, ap. 42', customer_phone: '(11) 90000-0001', amount_due: '89.90', note: 'Troco para R$ 100.' },
  { customer_name: 'Paulo Exemplo', address: 'Avenida Modelo, 1500, casa 3', customer_phone: '(11) 90000-0002', amount_due: '0' },
  { customer_name: 'Rita Exemplo', address: 'Travessa do Teste, 8', amount_due: '54.00' },
]
const ANY_CUSTOMER = /Exemplo|Acácias|Modelo|Travessa/

/** Monta uma saída com estas entregas; devolve o que a equipe usa para mexer nela. */
async function buildRun(unit, courier, customers) {
  const stops = []
  for (const customer of customers) {
    const { delivery_id, version } = await api('POST', `${unit}/deliveries`, customer)
    stops.push({ delivery_id, expected_version: version })
  }
  const run = await api('POST', `${unit}/runs`, { courier_id: courier, stops })
  const path = `${unit}/runs/${run.run_id}`
  return {
    path,
    stops,
    depart: async () => api('POST', `${path}/departure`, { expected_version: (await api('GET', path)).version }),
    link: async () => (await api('POST', `${path}/courier-link`)).courier_token,
    outcomes: async () => (await api('GET', path)).stops.map((stop) => [stop.outcome, stop.settled_by]),
  }
}

// ── o celular do entregador ────────────────────────────────────────────────
const browser = await puppeteer.launch({ executablePath: chrome, headless: true, args: ['--no-first-run', '--no-default-browser-check'] })
const problems = []
const urls = []
const page = await (await browser.createBrowserContext()).newPage()
await page.setViewport({ width: 375, height: 740, isMobile: true, hasTouch: true, deviceScaleFactor: 2 })
page.on('request', (request) => urls.push(request.url()))
page.on('pageerror', (error) => problems.push(error.message))
page.on('console', (message) => {
  // Recusa esperada e a queda de rede provocada aparecem no console do navegador.
  if (message.type() === 'error' && !/Failed to load resource/.test(message.text())) problems.push(message.text())
})
const text = () => page.evaluate(() => document.body.innerText.replace(/\s+/g, ' '))
async function must(pattern) {
  await page
    .waitForFunction((source) => new RegExp(source).test(document.body.innerText.replace(/\s+/g, ' ')), { timeout: TIMEOUT }, pattern.source)
    .catch(async () => {
      throw new Error(`esperava ${pattern} e a tela diz: ${(await text()).slice(0, 400)}`)
    })
}
/** Toca no botão pelo nome, dentro da parada (pelo cliente) ou da folha aberta. */
async function tap(name, customer = null) {
  const handle = await page.waitForFunction(
    (wanted, who) => {
      const scope =
        document.querySelector('[role="dialog"]') ?? (who ? [...document.querySelectorAll('li')].find((li) => li.textContent.includes(who)) : document)
      return [...(scope?.querySelectorAll('button, label') ?? [])].find((el) => el.textContent.trim() === wanted && !el.disabled)
    },
    { timeout: TIMEOUT },
    name,
    customer,
  )
  await handle.evaluate((el) => el.scrollIntoView({ block: 'center' }))
  await handle.tap()
}
const shot = async (name) => args.shots && page.screenshot({ path: join(args.shots, `${name}.png`), fullPage: true })
const step = async (check, run) => {
  try {
    await run()
    emit('OK', check)
  } catch (error) {
    emit('FALHOU', check, error.message.split('\n')[0])
  }
}
const expect = (condition, detail) => {
  if (!condition) throw new Error(detail)
}
const secrets = []
const open = async (code) => {
  secrets.push(code)
  await page.goto('about:blank')
  await page.goto(`${SPA}/entrega#${code}`, { waitUntil: 'networkidle0' })
}

try {
  token = (await api('POST', '/auth/login', { email: OWNER, password: PASSWORD })).access_token
  const unitId = (await api('GET', '/me')).units[0].id
  const unit = `/units/${unitId}`
  const courier = (await api('POST', `${unit}/couriers`, { name: 'Entregador de teste', phone: '(11) 90000-0009' })).courier_id
  const first = await buildRun(unit, courier, CUSTOMERS)
  const code = await first.link()

  await step('em montagem: mostra as paradas e não deixa marcar', async () => {
    await open(code)
    await must(/ainda não foi liberada/)
    await must(/Marina Exemplo/)
    expect(!/Não entregue/.test(await text()), 'há botão de marcar')
    await shot('1-em-montagem')
  })
  await step('o código sai do endereço, e recarregar continua abrindo', async () => {
    expect((await page.evaluate(() => location.href)) === `${SPA}/entrega`, 'o endereço ainda tem algo além de /entrega')
    await first.depart()
    await page.reload({ waitUntil: 'networkidle0' })
    await must(/1\. Marina Exemplo.*2\. Paulo Exemplo.*3\. Rita Exemplo/)
    expect(/Entregue/.test(await text()), 'a saída saiu, e não dá para marcar')
  })
  await step('cabe em 375 px, com mapa, telefone, valor e alvos de toque de 48 px', async () => {
    const seen = await page.evaluate(() => ({
      fits: document.documentElement.scrollWidth <= window.innerWidth,
      links: [...document.querySelectorAll('li a')].map((a) => a.href),
      short: [...document.querySelectorAll('li button, li a')].filter((el) => el.getBoundingClientRect().height < 48).length,
    }))
    expect(seen.fits, 'rola de lado')
    expect(seen.links.some((href) => href.startsWith('https://www.google.com/maps/')), 'sem link do mapa')
    expect(seen.links.includes('tel:11900000001'), 'sem link de ligar')
    expect(seen.short === 0, `${seen.short} alvos com menos de 48 px`)
    await must(/R\$ 89,90/)
    await must(/Já está pago/)
    await shot('2-em-rota')
  })
  await step('marcar como entregue grava, como marcado pelo link', async () => {
    await tap('Entregue', 'Marina')
    await must(/Marcar como entregue\?/)
    await shot('3-confirmar')
    await tap('Marcar como entregue')
    await must(/1 de 3 paradas marcadas/)
    const [outcome] = await first.outcomes()
    expect(outcome.join() === 'delivered,courier_link', `o servidor guardou ${outcome}`)
  })
  await step('sem sinal: diz que não foi enviado e envia quando o sinal volta', async () => {
    await page.setOfflineMode(true)
    await tap('Não entregue', 'Paulo')
    await must(/Por que não foi entregue/)
    await shot('4-motivo')
    await tap('Cliente ausente')
    await tap('Marcar como não entregue')
    await must(/1 parada marcada ainda não foi enviada/)
    expect((await first.outcomes())[1][0] === null, 'o servidor já tinha o desfecho')
    await shot('5-sem-sinal')
    await page.setOfflineMode(false)
    await must(/2 de 3 paradas marcadas/)
    expect((await first.outcomes())[1].join() === 'not_delivered,courier_link', 'o desfecho não chegou')
  })
  await step('a equipe marca antes: o entregador é avisado e vale o que está gravado', async () => {
    const second = await buildRun(unit, courier, [CUSTOMERS[2], CUSTOMERS[0]])
    await second.depart()
    await open(await second.link())
    await must(/1\. Rita Exemplo/)
    await api('POST', `${second.path}/stops/${second.stops[0].delivery_id}/failure`, { reason: 'cancelled' })
    await tap('Entregue', 'Rita')
    await tap('Marcar como entregue')
    await must(/Parada 1: o restaurante já tinha marcado diferente/)
    await must(/Não entregue: pedido cancelado/)
    await shot('6-ja-marcada')
    const old = secrets.at(-1)
    const fresh = await second.link()
    await tap('Atualizar')
    await must(/Este link não abre nenhuma entrega/)
    expect(!ANY_CUSTOMER.test(await text()), 'há dado de cliente na tela')
    await shot('7-link-trocado')
    await open(old)
    await must(/Este link não abre nenhuma entrega/)
    await open(fresh)
    await must(/Marina Exemplo/)
  })
  await step('a última parada encerra a saída, e o link deixa de abrir', async () => {
    await open(code)
    await tap('Entregue', 'Rita')
    await tap('Marcar como entregue')
    await must(/Saída encerrada/)
    expect(!ANY_CUSTOMER.test(await text()), 'há dado de cliente na tela')
    await shot('8-encerrada')
    await page.reload({ waitUntil: 'networkidle0' })
    await must(/Este link não abre nenhuma entrega/)
    const leftovers = await page.evaluate(() => JSON.stringify([{ ...sessionStorage }, { ...localStorage }]))
    expect(!leftovers.includes(code) && !ANY_CUSTOMER.test(leftovers), 'sobrou algo no navegador')
  })
  await step('o código não vai em URL nenhuma, e a página não baixa a sessão da equipe', async () => {
    // O `#` do primeiro pedido é do navegador: o servidor não o recebe.
    const sent = urls.map((url) => url.split('#')[0])
    expect(!sent.some((url) => secrets.some((secret) => url.includes(secret))), 'há código em URL')
    expect(!sent.some((url) => /auth\/|\/me$|session/.test(url)), 'pediu algo da sessão')
  })
  await step('console sem erro', async () => expect(problems.length === 0, problems.join(' | ')))
} catch (error) {
  emit('FALHOU', 'preparar a saída', error.message.split('\n')[0])
}
await browser.close()
emit('', `${failures === 0 ? 'nenhuma falha' : `${failures} falha(s)`}`)
finish(failures === 0 ? 0 : 1)
