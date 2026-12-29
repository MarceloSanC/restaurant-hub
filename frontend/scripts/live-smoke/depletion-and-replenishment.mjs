#!/usr/bin/env node
/**
 * Validação LIVE da baixa do dia e da reposição (Stage 9.4), em 375 px de largura: dia não importado e
 * dia importado, pendência até a tela que a resolve e a volta, baixa, refazer sem somar, insumo contado,
 * lançamento no histórico, ponto de reposição, lista e aviso por e-mail. GRAVA no restaurante da conta e
 * **substitui a venda de hoje** da primeira unidade: use um de teste.
 *
 * Variáveis: LIVE_PASSWORD e LIVE_OWNER (obrigatórias), SPA_URL, API_URL, CHROME_PATH, LIVE_TIMEOUT_MS,
 * e SHOTS=<pasta> para guardar uma imagem de cada tela.
 *
 * Exit codes: 0 tudo certo · 1 alguma verificação falhou · 2 erro de ambiente
 */
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import puppeteer from 'puppeteer-core'

const { LIVE_PASSWORD, LIVE_OWNER, SHOTS } = process.env
const SPA = (process.env.SPA_URL ?? 'http://localhost:5173').replace(/\/$/, '')
const API = `${(process.env.API_URL ?? 'http://localhost:8000').replace(/\/$/, '')}/api/v1`
const TIMEOUT = Number(process.env.LIVE_TIMEOUT_MS ?? 15000)
const executablePath = [
  process.env.CHROME_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
].find((path) => path && existsSync(path))
if (!LIVE_PASSWORD || !LIVE_OWNER || !executablePath) {
  console.error('ERRO    faltam LIVE_PASSWORD, LIVE_OWNER ou o Chrome (ver scripts/live-smoke/README.md)')
  process.exit(2)
}

let failures = 0
const report = (ok, check, detail = '') => {
  if (!ok) failures += 1
  console.log(`${ok ? 'OK     ' : 'FALHOU '} ${check}${ok || !detail ? '' : ` — ${detail}`}`)
}

// ── preparo pela API: unidade, insumos, um produto com ficha e a venda por arquivo ──
let token = null
async function api(method, path, body) {
  const csv = typeof body === 'string'
  const response = await fetch(`${API}${path}`, {
    method,
    headers: { 'Content-Type': csv ? 'text/csv' : 'application/json', ...(token && { Authorization: `Bearer ${token}` }) },
    body: body === undefined ? undefined : csv ? body : JSON.stringify(body),
  })
  const text = await response.text()
  if (!response.ok) throw new Error(`${method} ${path}: ${response.status} ${text.slice(0, 200)}`)
  return text ? JSON.parse(text) : null
}
const run = String(Date.now() % 100_000_000)
const names = { flour: `Farinha ${run}`, cheese: `Queijo ${run}`, pizza: `Pizza ${run}`, buffet: `Buffet ${run}` }
const codes = { pizza: `P${run}`, buffet: `B${run}` }

let unitId, day, emptyDay
try {
  token = (await api('POST', '/auth/login', { email: LIVE_OWNER, password: LIVE_PASSWORD })).access_token
  const [unit] = (await api('GET', '/me')).units
  unitId = unit.id
  const inZone = (daysAgo) =>
    new Intl.DateTimeFormat('en-CA', { timeZone: unit.timezone }).format(new Date(Date.now() - daysAgo * 86_400_000))
  // Hoje ainda não acabou: a contagem do meio do roteiro só encerra o insumo depois da primeira baixa.
  day = inZone(0)
  // Um dia que ninguém importou.
  for (let ago = 1; ago < 60 && !emptyDay; ago += 1) {
    const found = await fetch(`${API}/units/${unitId}/sales-depletions/${inZone(ago)}`, { headers: { Authorization: `Bearer ${token}` } })
    if (found.status === 404) emptyDay = inZone(ago)
  }
} catch (error) {
  console.error(`ERRO    preparo pela API: ${error.message}`)
  process.exit(2)
}
const brDay = (iso) => iso.split('-').reverse().join('/')
const sell = (rows) =>
  api(
    'POST',
    `/units/${unitId}/sales/imports`,
    ['dia;codigo;nome;quantidade;valor_total', ...rows.map(([code, name, quantity]) => `${brDay(day)};${code};${name};${quantity};100,00`)].join('\n'),
  )
const flour = await api('POST', `/units/${unitId}/ingredients`, { name: names.flour, measure: 'kg' })
const cheese = await api('POST', `/units/${unitId}/ingredients`, { name: names.cheese, measure: 'kg' })
await api('POST', `/units/${unitId}/stock/${flour.ingredient_id}/receipts`, { quantity: '10' })
await api('POST', `/units/${unitId}/stock/${cheese.ingredient_id}/receipts`, { quantity: '5' })
const pizza = await api('POST', '/products', { name: names.pizza, group: null, pos_code: codes.pizza })
await api('PUT', `/products/${pizza.id}/recipe`, {
  expected_version: 0,
  items: [
    { ingredient_id: flour.ingredient_id, quantity: '0.25' },
    { ingredient_id: cheese.ingredient_id, quantity: '0.1' },
  ],
})
const newest = async (ingredient) => (await api('GET', `/units/${unitId}/stock/${ingredient.ingredient_id}/entries`))[0]

// ── navegador ──
const browser = await puppeteer.launch({ executablePath, headless: true, args: ['--no-first-run', '--no-default-browser-check'] })
const page = await (await browser.createBrowserContext()).newPage()
await page.setViewport({ width: 375, height: 812, deviceScaleFactor: 2, isMobile: true, hasTouch: true })
page.setDefaultTimeout(TIMEOUT)

const body = () => page.evaluate(() => document.body.innerText.replace(/\s+/g, ' '))
async function expectText(pattern, check) {
  const ok = await page
    .waitForFunction((source) => new RegExp(source).test(document.body.innerText.replace(/\s+/g, ' ')), {}, pattern.source)
    .then(() => true, () => false)
  report(ok, check, ok ? '' : (await body()).slice(0, 500))
}
/** O último botão ou link com o nome: o do diálogo vem depois do que o abriu. */
async function click(name) {
  const find = (n) =>
    [...document.querySelectorAll('button, a')].filter((el) => !el.disabled && [el.textContent.trim(), el.getAttribute('aria-label')].includes(n)).at(-1)
  await page.waitForFunction(find, {}, name)
  await page.evaluate((source, n) => new Function(`return (${source})`)()(n).click(), find.toString(), name)
}
async function type(selector, value) {
  await page.waitForSelector(selector)
  await page.$eval(selector, (el) => el.select?.())
  await page.type(selector, value)
}
async function pick(selector, label) {
  await page.waitForFunction((s, l) => [...(document.querySelector(s)?.options ?? [])].some((o) => o.text === l), {}, selector, label)
  await page.select(selector, await page.$eval(selector, (el, l) => [...el.options].find((o) => o.text === l).value, label))
}
async function shot(name) {
  if (SHOTS) await page.screenshot({ path: join(SHOTS, `${name}.png`), fullPage: true })
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  report(overflow <= 0, `${name}: cabe em 375 px`, `sobram ${overflow} px`)
}
/** Dois diálogos seguidos com os mesmos campos: o anterior precisa sair da tela. */
const dialogClosed = () => page.waitForFunction(() => !document.querySelector('[role="dialog"]'))
const open = (path) => page.goto(`${SPA}${path}`, { waitUntil: 'domcontentloaded' })
const stock = `/u/${unitId}/estoque`

try {
  await open('/login')
  await type('#email', LIVE_OWNER)
  await type('#password', LIVE_PASSWORD)
  await page.click('form button[type="submit"]')
  await page.waitForFunction(() => !location.pathname.startsWith('/login') && document.querySelector('main h1'))

  if (emptyDay) {
    await open(`${stock}/baixa?dia=${emptyDay}`)
    await expectText(/A venda deste dia não foi importada.*Não quer dizer que não houve venda/, 'dia que ninguém importou: diz que não se sabe')
    await shot('baixa-1-nao-importado')
  }

  await sell([
    [codes.pizza, names.pizza, '10'],
    [codes.buffet, names.buffet, '4'],
  ])
  await open(`/u/${unitId}/vendas?dia=${day}`)
  await click('Ver baixa no estoque')
  await expectText(new RegExp(`(Ainda não baixado|Falta refazer).*Código sem produto.*${names.buffet}`), 'venda do dia leva à baixa, com o código sem produto à vista')
  await expectText(new RegExp(`${names.flour} -2,5 kg Saldo 10 kg → 7,5 kg`), 'prévia: o que sai e o saldo que fica')
  await expectText(/Este dia ainda não acabou/, 'dia aberto: avisa antes de baixar')
  await shot('baixa-2-previa')
  // Rodado de novo no mesmo dia, a baixa anterior já existe e o botão é o de refazer.
  await click((await body()).includes('Falta refazer') ? 'Refazer baixa' : 'Dar baixa')
  await expectText(/Baixado .*Última baixa em/, 'baixa feita, com quem e quando')
  let last = await newest(flour)
  report(last.kind === 'sale' && last.sales_day === day && last.balance_after === '7.500', 'o livro tem a venda do dia', JSON.stringify(last))

  await click(`Cadastrar produto ${names.buffet}`)
  await page.waitForSelector('#product-pos-code')
  const filled = await page.$eval('#product-pos-code', (el) => el.value)
  report(filled === codes.buffet, 'o cadastro abre com o código do caixa', filled)
  await shot('baixa-3-cadastro')
  await click('Cadastrar produto')
  await expectText(/Ficha técnica.*Nenhum insumo na ficha/, 'cadastrado, segue para a ficha técnica')
  await pick('#recipe-add', names.flour)
  await click('Adicionar')
  await type('main form input[inputmode="decimal"]', '0,5')
  await click('Salvar ficha')
  await expectText(/Falta refazer.*substitui, não soma/, 'salva a ficha, volta ao dia, que pede para refazer')
  await expectText(new RegExp(`${names.flour} -4,5 kg Era -2,5 kg · Saldo 7,5 kg → 5,5 kg`), 'refazer mostra o que era e o que fica')
  await shot('baixa-4-refazer')
  await click('Refazer baixa')
  // Sem olhar as contagens: no mesmo dia, a do roteiro anterior continua na lista.
  await expectText(/^(?!.*(Código sem produto|sem ficha técnica)).*Baixado .*Última baixa em/, 'refeita, sem código nem ficha pendente')
  last = await newest(flour)
  report(last.balance_after === '5.500', 'refazer substituiu: o saldo desceu 4,5 kg ao todo, e não 7', JSON.stringify(last))
  await api('PUT', `/units/${unitId}/sales-depletions/${day}`)
  report((await newest(flour)).number === last.number, 'repetir sem mudança não lança nada')

  await api('POST', `/units/${unitId}/stock/${cheese.ingredient_id}/counts`, { counted_quantity: '3' })
  await sell([
    [codes.pizza, names.pizza, '20'],
    [codes.buffet, names.buffet, '4'],
  ])
  await open(`${stock}/baixa?dia=${day}`)
  await expectText(new RegExp(`Insumo já contado \\d+ .*${names.cheese} Gasto na venda: 2 kg · baixado: 1 kg · saldo agora: 3 kg`), 'insumo contado depois fica de fora, com o motivo')
  await shot('baixa-5-contado')
  await click('Refazer baixa')
  await expectText(/Baixado .*Última baixa em/, 'os outros insumos seguem')
  report((await newest(cheese)).kind === 'count', 'a contagem continua valendo')

  await open(`${stock}?insumo=${flour.ingredient_id}`)
  await expectText(new RegExp(`Venda de ${brDay(day)}.*Ver o dia`), 'histórico mostra a venda e o dia dela')
  await shot('estoque-historico')

  await open(`${stock}/reposicao`)
  await expectText(new RegExp(`Sem ponto .*${names.flour}`), 'insumo sem ponto pode receber um')
  await click(`Definir ponto de ${names.flour}`)
  await type('#reorder-point', '10')
  await shot('reposicao-1-definir')
  await click('Salvar ponto')
  await dialogClosed()
  await click(`Definir ponto de ${names.cheese}`)
  await type('#reorder-point', '30')
  await click('Salvar ponto')
  await dialogClosed()
  await expectText(new RegExp(`Para repor.*${names.cheese} Há 3 kg · ponto 30 kg Falta 27 kg.*${names.flour} Há 3 kg · ponto 10 kg Falta 7 kg`), 'lista: quanto há, o ponto e a diferença, com o que falta mais primeiro')
  await shot('reposicao-2-lista')
  await click(`Mudar ponto de ${names.cheese}`)
  await click('Tirar ponto')
  await dialogClosed()
  await expectText(new RegExp(`Sem ponto .*${names.cheese}`), 'tirar o ponto devolve o insumo aos sem ponto')

  const alertIs = (on) =>
    page
      .waitForFunction((state) => document.querySelector('#stock-alert:not([disabled])')?.getAttribute('aria-checked') === state, {}, String(on))
      .then(() => true, () => false)
  await page.waitForSelector('#stock-alert')
  const before = (await page.$eval('#stock-alert', (el) => el.getAttribute('aria-checked'))) === 'true'
  await page.click('#stock-alert')
  await alertIs(!before)
  await page.reload({ waitUntil: 'domcontentloaded' })
  report(await alertIs(!before), 'o aviso por e-mail mudou e continua assim depois de recarregar')
  await page.click('#stock-alert')
  report(await alertIs(before), 'o aviso voltou ao que era')
} catch (error) {
  report(false, 'roteiro até o fim', `${error.message.split('\n')[0]} em ${page.url()} — ${(await body()).slice(0, 400)}`)
  if (SHOTS) await page.screenshot({ path: join(SHOTS, 'falha.png') })
} finally {
  await browser.close()
}
console.log(failures === 0 ? 'tudo certo' : `${failures} falha(s)`)
process.exit(failures ? 1 : 0)
