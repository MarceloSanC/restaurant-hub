#!/usr/bin/env node
/**
 * Roteiro LIVE da importação de produtos do Eyemobile (Stage 10.3 do frontend), no celular de 375 px: sem as
 * chaves, a prévia, o ajuste de um produto, a gravação e a segunda leitura.
 *
 * ESTE GRAVA: as chaves do Eyemobile, um produto sem código e tudo o que a conta de lá tiver de novo. Rode
 * num restaurante de teste sem as chaves gravadas, com o backend apontando para um Eyemobile falso
 * (`EYEMOBILE_BASE_URL`; o servidor é o de `backend/tests/fakes/features/pos/eyemobile_server.py`) que
 * tenha ao menos três produtos novos.
 *
 * Uso (variáveis: `scripts/live-smoke/README.md`):
 *   LIVE_PASSWORD=… LIVE_OWNER=dono@… LIVE_MANAGER=gerente@… POS_ACCESS_KEY=… POS_SECRET_KEY=… \
 *     node scripts/live-smoke/product-import.mjs --out <arquivo>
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
const { LIVE_PASSWORD: PASSWORD, LIVE_OWNER: OWNER, LIVE_MANAGER: MANAGER, POS_ACCESS_KEY, POS_SECRET_KEY } = process.env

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

emit('', `live-smoke product-import — SPA ${SPA} · API ${API} · ${new Date().toISOString()}`)
if (!PASSWORD || !OWNER || !MANAGER || !POS_ACCESS_KEY || !POS_SECRET_KEY) {
  fatal('faltam LIVE_PASSWORD, LIVE_OWNER, LIVE_MANAGER, POS_ACCESS_KEY ou POS_SECRET_KEY')
}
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
async function products() {
  const found = []
  for (let more = true; more; ) {
    const page = await api('GET', `/products?include_inactive=true&limit=200&offset=${found.length}`)
    found.push(...page.products)
    more = page.has_more
  }
  return found
}

const browser = await puppeteer.launch({ executablePath: chrome, headless: true, args: ['--no-first-run', '--no-default-browser-check'] })
const problems = []
/** Uma pessoa logada pela tela, no seu próprio navegador. */
async function person(email) {
  const page = await (await browser.createBrowserContext()).newPage()
  await page.setViewport({ width: 375, height: 740, deviceScaleFactor: 2 })
  page.on('pageerror', (error) => problems.push(error.message))
  page.on('console', (message) => {
    if (message.type() === 'error' && !/Failed to load resource/.test(message.text())) problems.push(message.text())
  })
  const text = () => page.evaluate(() => document.body.innerText.replace(/\s+/g, ' '))
  const must = async (pattern) => {
    await page
      .waitForFunction((source) => new RegExp(source).test(document.body.innerText.replace(/\s+/g, ' ')), { timeout: TIMEOUT }, pattern.source)
      .catch(async () => {
        throw new Error(`esperava ${pattern} e a tela diz: ${(await text()).slice(-400)}`)
      })
  }
  const click = async (name) => {
    const handle = await page.waitForFunction(
      (source) => [...document.querySelectorAll('button, a')].find((el) => new RegExp(source).test(el.getAttribute('aria-label') ?? el.textContent.trim()) && !el.disabled),
      { timeout: TIMEOUT },
      name.source,
    )
    await handle.evaluate((el) => el.scrollIntoView({ block: 'center' }))
    await handle.click()
  }
  await page.goto(`${SPA}/login`, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('#email', { timeout: TIMEOUT })
  await page.type('#email', email)
  await page.type('#password', PASSWORD)
  await page.click('form button[type="submit"]')
  await page.waitForFunction(() => !location.pathname.startsWith('/login') && document.querySelector('main h1'), { timeout: TIMEOUT })
  return {
    page,
    text,
    must,
    click,
    go: (path) => page.goto(`${SPA}${path}`, { waitUntil: 'domcontentloaded' }),
    fits: () => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    shot: async (name) => args.shots && page.screenshot({ path: join(args.shots, `${name}.png`) }),
  }
}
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

try {
  token = (await api('POST', '/auth/login', { email: OWNER, password: PASSWORD })).access_token
  if ((await api('GET', '/pos/connection')).connected) fatal('o restaurante já tem chaves do Eyemobile: use um sem')
  const owner = await person(OWNER)
  const manager = await person(MANAGER)

  await step('sem as chaves: o dono é levado à configuração, e o gerente sabe com quem falar', async () => {
    await owner.go('/produtos')
    await owner.click(/^Trazer do Eyemobile$/)
    await owner.must(/O Eyemobile não está ligado/)
    await owner.click(/^Abrir Configurações › Eyemobile$/)
    await owner.must(/Chaves do Eyemobile/)
    await manager.go('/produtos/importar')
    await manager.must(/Quem grava as chaves do Eyemobile é o dono/)
    await manager.shot('p1-sem-chaves')
  })

  await api('PUT', '/pos/connection/credentials', { access_key: POS_ACCESS_KEY, secret_key: POS_SECRET_KEY })
  const { items } = await api('GET', '/products/pos-import')
  const fresh = items.filter((item) => item.status === 'new' && item.active)
  const [twin, renamed] = fresh.filter((item) => item.same_name.length === 0)
  // Um produto daqui, sem código e com o nome de um de lá em outra caixa.
  const mine = await api('POST', '/products', { name: twin.name.toUpperCase(), group: 'Grupo daqui', pos_code: null })

  await step('a prévia separa novo, cadastrado e o que não cabe, e não grava', async () => {
    const before = JSON.stringify(await products())
    await manager.go('/produtos/importar')
    await manager.must(new RegExp(`${items.length} produtos no Eyemobile`))
    await manager.must(new RegExp(`Liga a “${mine.name}”, que só recebe o código`))
    if (items.some((item) => item.status === 'invalid')) await manager.must(/Não cabem no cadastro/)
    expect(await manager.fits(), 'rola de lado em 375 px')
    expect(JSON.stringify(await products()) === before, 'a prévia mudou o cadastro')
    await manager.shot('p2-previa')
  })
  await step('grava o nome e o grupo conferidos, liga sem mudar o resto e aponta o código que outra pessoa usou', async () => {
    await manager.page.type('#import-search', renamed.pos_code)
    await manager.click(new RegExp(`^Ajustar ${renamed.name}$`))
    const group = await manager.page.waitForSelector(`[id="pos-${renamed.pos_code}-group"]`)
    await group.type('Grupo conferido')
    await manager.shot('p3-ajuste')
    // Outra pessoa usa um dos códigos enquanto o gerente confere.
    const stolen = fresh.find((item) => item.pos_code !== twin.pos_code && item.pos_code !== renamed.pos_code)
    await api('POST', '/products', { name: 'Cadastrado no meio', group: null, pos_code: stolen.pos_code })
    await manager.click(/^Cadastrar .* e ligar 1$/)
    await manager.must(/Ficaram de fora/)
    await manager.must(/o código já é de “Cadastrado no meio”/)
    await manager.shot('p4-resultado')
    const stored = await products()
    const linked = stored.find((product) => product.id === mine.id)
    expect(linked.pos_code === twin.pos_code && linked.name === mine.name && linked.group === mine.group, `o ligado ficou ${JSON.stringify(linked)}`)
    const created = stored.find((product) => product.pos_code === renamed.pos_code)
    expect(created?.group === 'Grupo conferido', `o cadastrado ficou ${JSON.stringify(created)}`)
    expect(stored.filter((product) => product.pos_code === stolen.pos_code).length === 1, 'o código ficou com dois produtos')
  })
  await step('ler de novo mostra tudo como já cadastrado', async () => {
    await manager.click(/^Ler o Eyemobile de novo$/)
    await manager.must(new RegExp(`${items.filter((i) => i.status !== 'invalid' && i.active).length} já cadastrados`))
  })
  await step('console sem erro', async () => expect(problems.length === 0, problems.join(' | ')))
} catch (error) {
  emit('FALHOU', 'preparar a importação', error.message.split('\n')[0])
}
await browser.close()
emit('', `${failures === 0 ? 'nenhuma falha' : `${failures} falha(s)`}`)
finish(failures === 0 ? 0 : 1)
