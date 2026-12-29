#!/usr/bin/env node
/**
 * Validação LIVE da nota de compra e da ficha técnica (issue #389), em 375 px de largura: recusa
 * explicada, item ligado com conversão, entrada, nota repetida, segunda nota já ligada, estorno, e a
 * ficha com duas pessoas editando. GRAVA no restaurante da conta: use um de teste. O XML é fictício.
 *
 * Variáveis: LIVE_PASSWORD e LIVE_OWNER (obrigatórias), SPA_URL, CHROME_PATH, LIVE_TIMEOUT_MS, e
 * SHOTS=<pasta> para guardar uma imagem de cada tela.
 *
 * Exit codes: 0 tudo certo · 1 alguma verificação falhou · 2 erro de ambiente
 */
import { existsSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import puppeteer from 'puppeteer-core'
import { nfeXml } from '../../src/test/nfe.ts'

const { LIVE_PASSWORD, LIVE_OWNER, SHOTS } = process.env
const SPA = (process.env.SPA_URL ?? 'http://localhost:5173').replace(/\/$/, '')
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

const files = mkdtempSync(join(tmpdir(), 'nfe-ficticia-'))
const browser = await puppeteer.launch({ executablePath, headless: true, args: ['--no-first-run', '--no-default-browser-check'] })
const page = await (await browser.createBrowserContext()).newPage()
await page.setViewport({ width: 375, height: 812, deviceScaleFactor: 2, isMobile: true, hasTouch: true })
page.setDefaultTimeout(TIMEOUT)

const text = (selector = 'main') => page.evaluate((s) => document.querySelector(s)?.innerText.replace(/\s+/g, ' ') ?? '', selector)
/** Espera o texto em `main`, no diálogo ou no aviso; devolve se apareceu. */
const sees = (pattern) =>
  page
    .waitForFunction((source) => new RegExp(source).test(document.body.innerText.replace(/\s+/g, ' ')), {}, pattern.source)
    .then(() => true, () => false)
async function expectText(pattern, check) {
  const ok = await sees(pattern)
  report(ok, check, ok ? '' : (await text('body')).slice(0, 400))
}
/** O último botão com o nome: o do diálogo vem depois do que o abriu. */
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
async function upload(name, content) {
  const path = join(files, name)
  writeFileSync(path, content)
  await (await page.waitForSelector('#invoice-file')).uploadFile(path)
}
const open = (path) => page.goto(`${SPA}${path}`, { waitUntil: 'domcontentloaded' })
const balanceIs = async (stock, name, amount, check) => {
  await open(`${stock}?q=${encodeURIComponent(name)}`)
  await expectText(new RegExp(`${name} ${amount}`), check)
}

try {
  await open('/login')
  await type('#email', LIVE_OWNER)
  await type('#password', LIVE_PASSWORD)
  await page.click('form button[type="submit"]')
  await page.waitForFunction(() => !location.pathname.startsWith('/login') && document.querySelector('main h1'))

  // A unidade sai da rota da Escala, que o redirecionamento do índice resolve.
  const unitId = await page.evaluate(async () => {
    await new Promise((resolve) => setTimeout(resolve, 1500))
    return [...document.querySelectorAll('a')].map((a) => /\/u\/([^/]+)\//.exec(a.href)?.[1]).find(Boolean) ?? null
  })
  if (!unitId) throw new Error('nenhum link de unidade no início')
  const stock = `/u/${unitId}/estoque`
  const run = Date.now() % 100_000_000
  const ingredient = `Tomate de teste ${run}`
  const supplierTaxId = `11${String(run).padStart(8, '0')}0181`
  const box = { code: 'TOM-01', description: `TOMATE CX 20KG ${run}`, unit: 'CX', quantity: '2.0000', total: '180.00' }
  const invoice = (number, options = {}) => nfeXml([box], { number, supplierTaxId, ...options })

  await open(`${stock}/notas/nova`)
  await page.waitForSelector('#invoice-file')
  await shot('nota-1-escolher')
  await upload('cancelada.xml', invoice(1, { status: '101' }))
  await expectText(/foi cancelada pelo fornecedor/, 'nota cancelada: recusa explicada')
  await shot('nota-2-recusa')
  await upload('devolucao.xml', invoice(1, { purpose: '4' }))
  await expectText(/é de devolução, não de compra/, 'nota de devolução: recusa explicada')
  await upload('danfe.xml', '%PDF-1.7')
  await expectText(/o PDF \(DANFE\) e o aviso de cancelamento não servem/, 'PDF: recusa explicada')

  await upload('nota.xml', invoice(1))
  await expectText(/Emitida para Cantina Fictícia/, 'nota lida pelo servidor, com o destinatário à vista')
  await expectText(/Falta ligar \(1\)/, 'item novo vem por ligar')
  await shot('nota-3-conferir')
  await click('Ligar a um insumo')
  await click('Novo insumo')
  await type('#ingredient-name', ingredient)
  await pick('#ingredient-measure', 'Quilo (kg)')
  await click('Cadastrar insumo')
  await type('#link-factor', '20')
  await expectText(/2 CX na nota = 40 kg no estoque/, 'conversão mostrada antes de ligar')
  await shot('nota-4-ligar')
  await click('Ligar item')
  await expectText(/Prontos \(1\)/, 'item ligado fica pronto')
  await shot('nota-5-pronta')
  await balanceIs(stock, ingredient, '0 kg', 'sair no meio não lança nada')

  await open(`${stock}/notas/nova`)
  await upload('nota.xml', invoice(1))
  await expectText(/Prontos \(1\)/, 'a ligação ficou guardada para a volta')
  await click('Lançar no estoque')
  await expectText(/Notas de compra .*Nota nº 1, série 1/, 'nota lançada aparece na lista')
  await shot('nota-6-lista')
  await balanceIs(stock, ingredient, '40 kg', 'o saldo subiu 40 kg')

  await open(`${stock}/notas/nova`)
  await upload('nota.xml', invoice(1))
  await expectText(/Esta nota já deu entrada no estoque/, 'nota repetida: recusa explicada')
  await upload('nota2.xml', invoice(2))
  await expectText(/Prontos \(1\).*\+40 kg/, 'segunda nota do fornecedor já vem ligada')
  await open(`${stock}/notas`)
  await click(`Estornar nota nº 1 de Hortifruti Fictício Ltda`)
  await click('Estornar nota')
  await expectText(/Estornada em/, 'nota estornada')
  await balanceIs(stock, ingredient, '0 kg', 'o estorno devolveu o saldo')

  // Ficha técnica: cadastra o produto e edita em duas abas.
  const product = `Molho de teste ${run}`
  await open('/produtos')
  await click('Novo produto')
  await type('#product-name', product)
  await click('Cadastrar produto')
  await click(`Ficha técnica de ${product}`)
  await expectText(/Nenhum insumo na ficha/, 'produto novo começa sem ficha')
  await pick('#recipe-add', ingredient)
  await click('Adicionar')
  await type('main form input[inputmode="decimal"]', '0,2')
  await shot('ficha-1-editar')
  await click('Salvar ficha')
  await page.waitForFunction(() => location.pathname === '/produtos')
  await click(`Ficha técnica de ${product}`)
  await page.waitForSelector('main form input[inputmode="decimal"]')
  const recipePath = await page.evaluate(() => location.pathname)
  const other = await page.browserContext().newPage()
  await other.goto(`${SPA}${recipePath}`, { waitUntil: 'domcontentloaded' })
  await other.waitForSelector('main form input[inputmode="decimal"]', { timeout: TIMEOUT })
  await other.$eval('main form input[inputmode="decimal"]', (el) => el.select())
  await other.type('main form input[inputmode="decimal"]', '0,3')
  await other.evaluate(() => [...document.querySelectorAll('main button')].find((b) => b.textContent.trim() === 'Salvar ficha').click())
  await other.waitForFunction(() => location.pathname === '/produtos', { timeout: TIMEOUT })
  await other.close()
  await page.bringToFront()
  await type('main form input[inputmode="decimal"]', '0,25')
  await click('Salvar ficha')
  await expectText(/Outra pessoa mudou esta ficha.*Ela gravou: 0,3 kg/, 'ficha mudada no meio da edição: avisa em vez de sobrescrever')
  await shot('ficha-2-conflito')
  await click('Salvar ficha')
  await page.waitForFunction(() => location.pathname === '/produtos')
  await open(recipePath)
  await page.waitForSelector('main form input[inputmode="decimal"]')
  const kept = await page.$eval('main form input[inputmode="decimal"]', (el) => el.value)
  report(kept === '0,25', 'a segunda confirmação grava a edição de quem conferiu', kept)
} catch (error) {
  report(false, 'roteiro até o fim', `${error.message.split('\n')[0]} em ${page.url()} — ${(await text('body')).slice(0, 400)}`)
  if (SHOTS) await page.screenshot({ path: join(SHOTS, 'falha.png') })
} finally {
  await browser.close()
  rmSync(files, { recursive: true, force: true })
}
console.log(failures === 0 ? 'tudo certo' : `${failures} falha(s)`)
process.exit(failures ? 1 : 0)
