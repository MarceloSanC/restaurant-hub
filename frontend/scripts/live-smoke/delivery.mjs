#!/usr/bin/env node
/**
 * Roteiro LIVE de entregadores, entregas e saídas (Stage 12.1): o dono no computador e o gerente no
 * celular de 375 px, ao mesmo tempo, do módulo desligado até a entrega que falhou ir em outra saída.
 *
 * Ao contrário do `roles.mjs`, ESTE GRAVA: desliga e liga o módulo Delivery, cadastra um entregador
 * (desativado no fim) e três entregas inventadas (todas encerradas no fim). Rode num restaurante de teste.
 *
 * Uso (variáveis: `scripts/live-smoke/README.md`):
 *   LIVE_PASSWORD=… LIVE_OWNER=dono@… LIVE_MANAGER=gerente@… node scripts/live-smoke/delivery.mjs --out <arquivo>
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
const { LIVE_PASSWORD: PASSWORD, LIVE_OWNER: OWNER, LIVE_MANAGER: MANAGER } = process.env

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

lines.push(`live-smoke delivery — SPA ${SPA} · API ${API} · ${new Date().toISOString()}`)
console.log(lines[0])
if (!PASSWORD || !OWNER || !MANAGER) fatal('faltam LIVE_PASSWORD, LIVE_OWNER ou LIVE_MANAGER')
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
async function setDelivery(delivery) {
  const { modules, version } = await api('GET', '/module-settings')
  if (modules.delivery !== delivery) await api('PUT', '/module-settings', { modules: { ...modules, delivery }, expected_version: version })
}
/** O que o entregador faz pela página dele, sem login: o código vai em cabeçalho. */
const byLink = (code, method = 'GET', path = '', body = undefined) =>
  fetch(`${API}/courier-run${path}`, {
    method,
    headers: { 'Content-Type': 'application/json', 'Courier-Token': code },
    body: body && JSON.stringify(body),
  })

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
    if (message.type() === 'error' && !/Failed to load resource|ERR_INTERNET_DISCONNECTED|ERR_FAILED/.test(message.text())) consoleErrors.push(message.text())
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
  // A unidade do gerente: é nela que as duas pessoas se encontram.
  const managerToken = (await api('POST', '/auth/login', { email: MANAGER, password: PASSWORD })).access_token
  const theirs = await fetch(`${API}/me`, { headers: { Authorization: `Bearer ${managerToken}` } }).then((r) => r.json())
  const unit = me.units.find((u) => u.id === theirs.units[0]?.id)
  if (!unit) fatal('o gerente não tem unidade')
  const base = `/u/${unit.id}/entregas`
  const mark = new Date().toISOString().slice(5, 19)
  const courier = `Entregador ${mark}`
  const [ana, bia, caio] = ['Ana', 'Bia', 'Caio'].map((name) => `${name} ${mark}`)
  const runNow = async () => {
    const { runs } = await api('GET', `/units/${unit.id}/runs`)
    return runs.at(-1)
  }
  const order = async () => (await runNow()).stops.map((stop) => stop.delivery.customer.name)

  await setDelivery(false)
  const owner = await person(OWNER, { width: 1360, height: 900 })
  const manager = await person(MANAGER, { width: 375, height: 812, isMobile: true, hasTouch: true })
  const fill = async (who, id, value) => {
    await who.page.waitForSelector(id, { timeout: TIMEOUT })
    await who.page.type(id, value)
  }
  const narrow = async () => {
    if (!(await manager.fits())) throw new Error('a tela rola para o lado em 375 px')
  }
  /** Marca a caixa da entrega no diálogo aberto. */
  const tick = async (who, name) => {
    const box = await who.page.waitForFunction(
      (wanted) => [...document.querySelectorAll('[role="dialog"] li label')].find((el) => el.textContent.includes(wanted))?.querySelector('button'),
      { timeout: TIMEOUT },
      name,
    )
    await box.click()
  }

  await step('módulo desligado: a rota explica e o menu não oferece Entregas', async () => {
    await owner.go(base)
    await owner.must('desligado')
    return !(await owner.page.$(`nav a[href="${base}"]`))
  })
  await step('o dono liga o módulo em Configurações, e Entregas aparece no menu', async () => {
    await owner.go('/configuracoes/modulos')
    await owner.page.waitForSelector('#module-delivery:not([disabled])', { timeout: TIMEOUT })
    await owner.page.click('#module-delivery')
    await owner.page.waitForSelector(`nav a[href="${base}"]`, { timeout: TIMEOUT })
    return (await api('GET', '/module-settings')).modules.delivery
  })
  await step('o gerente cadastra o entregador no celular; telefone curto é recusado no campo', async () => {
    await manager.go(`${base}/entregadores`)
    await manager.click('Novo entregador')
    await fill(manager, '#courier-name', courier)
    await fill(manager, '#courier-phone', '123')
    await manager.click('Cadastrar')
    await manager.must('Digite um telefone com DDD')
    await manager.page.$eval('#courier-phone', (el) => el.select())
    await manager.page.type('#courier-phone', '(11) 90000-0001')
    await manager.click('Cadastrar')
    await manager.must(`${courier}.*\\(11\\) 90000-0001`)
    await manager.shot('entregadores-375')
    await narrow()
  })
  await step('o dono digita três entregas', async () => {
    await owner.go(base)
    for (const [name, amount] of [[ana, '45,90'], [bia, '1.020,10'], [caio, '0']]) {
      await owner.click('Nova entrega')
      await fill(owner, '#delivery-customer', name)
      await fill(owner, '#delivery-address', 'Rua do Roteiro, 10, Centro')
      await fill(owner, '#delivery-amount', amount)
      await owner.click('Criar entrega')
      await owner.must(name)
    }
    await owner.must('Já pago')
  })
  await step('o gerente corrige o endereço no celular, e o dono vê sem recarregar', async () => {
    await manager.go(base)
    await manager.click(`Corrigir a entrega de ${ana}`)
    await fill(manager, '#delivery-address', ', ap 2')
    await manager.shot('corrigir-375')
    await manager.click('Salvar correção')
    await owner.must('Rua do Roteiro, 10, Centro, ap 2')
    await manager.shot('entregas-375')
    await narrow()
  })
  await step('o dono monta a saída na ordem marcada, com o total somado', async () => {
    await owner.click('Montar saída')
    await owner.page.waitForSelector('#run-courier', { timeout: TIMEOUT })
    const id = await owner.page.$$eval('#run-courier option', (options, name) => options.find((o) => o.textContent === name)?.value, courier)
    await owner.page.select('#run-courier', id)
    for (const name of [bia, ana, caio]) await tick(owner, name)
    await owner.must('3 entregas, R\\$ 1\\.066,00 a receber')
    await owner.shot('montar-saida')
    await owner.click('Montar saída')
    await owner.must(`Saída de ${courier}.*3 paradas`)
    return (await order()).join() === [bia, ana, caio].join()
  })
  const run = await owner.path()
  await step('reordenar só pelo teclado: o foco acompanha a parada', async () => {
    await owner.page.waitForSelector(`[aria-label="Descer ${bia}"]`, { timeout: TIMEOUT })
    await owner.page.focus(`[aria-label="Descer ${bia}"]`)
    await owner.page.keyboard.press('Enter')
    await owner.must(`${bia} agora é a 2ª parada de 3`)
    const focused = await owner.page.evaluate(() => document.activeElement?.getAttribute('aria-label'))
    if (focused !== `Descer ${bia}`) throw new Error(`o foco foi para ${focused}`)
    return (await order()).join() === [ana, bia, caio].join()
  })
  await step('reordenar por toque, no celular de 375 px', async () => {
    await manager.go(run)
    const button = await manager.page.waitForSelector(`[aria-label="Subir ${caio}"]`, { timeout: TIMEOUT })
    await button.evaluate((el) => el.scrollIntoView({ block: 'center' }))
    await button.tap()
    await manager.must(`${caio} agora é a 2ª parada de 3`)
    await manager.shot('saida-375')
    await narrow()
    return (await order()).join() === [ana, caio, bia].join()
  })
  await step('dois na mesma saída: o segundo, com a versão velha, recebe explicação e vê a ordem atual', async () => {
    // Congela a leitura do celular: sem isto, a atualização automática chegaria antes.
    let frozen = true
    await manager.page.setRequestInterception(true)
    const freeze = (request) => (frozen && request.method() === 'GET' && request.url().includes('/runs/') ? request.abort() : request.continue())
    manager.page.on('request', freeze)
    await owner.must(`Parada 2: ${caio}`)
    await owner.click(`Subir ${bia}`)
    await owner.must(`${bia} agora é a 2ª parada de 3`)
    const warned = manager.sees('Outra pessoa mudou esta saída agora há pouco')
    const button = await manager.page.$(`[aria-label="Retirar ${caio}"]`)
    await button.evaluate((el) => el.scrollIntoView({ block: 'center' }))
    frozen = false
    await button.tap()
    if (!(await warned)) throw new Error('sem a explicação')
    await manager.must(`Parada 2: ${bia}.*Parada 3: ${caio}`)
    manager.page.off('request', freeze)
    await manager.page.setRequestInterception(false)
    return (await order()).length === 3
  })
  let code = null
  await step('gera o link do entregador, com o aviso de quem vê os clientes; o código não é gravado no navegador', async () => {
    await manager.click('Gerar link')
    await manager.must('Quem tiver este link vê os clientes desta saída')
    code = await manager.page.evaluate(() => document.body.innerText.match(/\/entrega#([\w-]{20,})/)?.[1])
    await manager.shot('link-375')
    await narrow()
    const whatsapp = await manager.page.$$eval('a', (links) => links.find((a) => a.textContent.includes('WhatsApp'))?.href)
    if (!whatsapp?.startsWith('https://wa.me/5511900000001?text=')) throw new Error('o WhatsApp não vai para o entregador')
    if (await manager.page.evaluate((secret) => JSON.stringify({ ...localStorage, ...sessionStorage }).includes(secret), code)) throw new Error('o código ficou gravado')
    return (await byLink(code)).ok
  })
  await step('o outro aparelho vê que há link, sem o código; trocar derruba o antigo', async () => {
    await owner.must('Um link vale desde')
    if ((await owner.text()).includes(code)) throw new Error('o código aparece')
    await owner.click('Trocar link')
    await owner.click('Trocar link')
    await owner.must('Copiar link')
    const next = await owner.page.evaluate(() => document.body.innerText.match(/\/entrega#([\w-]{20,})/)?.[1])
    const [old, fresh] = [await byLink(code), await byLink(next)]
    code = next
    return !old.ok && fresh.ok
  })
  await step('o dono manda sair, e o celular passa a "Em rota" sem recarregar', async () => {
    await owner.click('Sair para entrega')
    await owner.must('ficam em rota, com R\\$ 1\\.066,00 a receber')
    await owner.click('Confirmar saída')
    await owner.must('0 com desfecho|já recebido')
    await manager.must(`Em rota.*Saída de ${courier}`)
    return (await runNow()).status === 'en_route'
  })
  await step('o entregador marca pelo link, e a tela diz que foi por ele', async () => {
    const first = (await runNow()).stops[0].delivery
    const response = await byLink(code, 'PUT', `/stops/${first.delivery_id}/outcome`, { outcome: 'delivered' })
    if (!response.ok) throw new Error(`o link respondeu ${response.status}`)
    await manager.must('Entregue às \\d\\d:\\d\\d, pelo link do entregador')
    await manager.must('45,90 já recebido')
  })
  await step('a equipe marca as outras; a última encerra e a não entregue sai da soma', async () => {
    await manager.click(`Não entregue: ${bia}`)
    await manager.must('O que houve')
    await manager.page.evaluate(() => [...document.querySelectorAll('[role="dialog"] label')].find((l) => l.textContent.includes('Cliente ausente')).click())
    await manager.shot('nao-entregue-375')
    await manager.click('Marcar como não entregue')
    await manager.must('Não entregue: cliente ausente às \\d\\d:\\d\\d, pela equipe')
    await owner.click(`Entregue: ${caio}`)
    await owner.click('Marcar como entregue')
    await owner.must('Encerrada')
    await owner.must('Recebido na saída.*R\\$ 45,90')
    await owner.shot('saida-encerrada')
    return !(await byLink(code)).ok
  })
  await step('a não entregue vai em outra saída, com o motivo à vista', async () => {
    await owner.go(`${base}?estado=not_delivered`)
    await owner.must(bia)
    await owner.page.waitForFunction(() => [...document.querySelectorAll('button')].some((b) => b.textContent.includes('Montar saída') && !b.disabled), { timeout: TIMEOUT })
    await owner.click('Montar saída')
    await owner.must(`${bia}.*Não entregue antes: cliente ausente`)
    const id = await owner.page.$$eval('#run-courier option', (options, name) => options.find((o) => o.textContent === name)?.value, courier)
    await owner.page.select('#run-courier', id)
    await tick(owner, bia)
    await owner.click('Montar saída')
    await owner.must('Tentativa anterior, às \\d\\d:\\d\\d: cliente ausente')
  })
  await step('sem rede, a saída avisa de que hora é o que se vê; com a rede de volta, o aviso some', async () => {
    await owner.page.setOfflineMode(true)
    await owner.must('Sem conexão com o servidor.*é a das \\d\\d:\\d\\d')
    await owner.page.setOfflineMode(false)
    await owner.page.waitForFunction(() => !document.body.innerText.includes('Sem conexão com o servidor'), { timeout: 30000 })
  })
  await step('cancela a saída, a entrega volta a pendente e é cancelada', async () => {
    await owner.click('Cancelar saída')
    await owner.click('Cancelar saída')
    await owner.must('Cancelada em')
    await owner.go(base)
    await owner.click(`Cancelar a entrega de ${bia}`)
    await owner.click('Cancelar entrega')
    await owner.must(`${bia}.*Não entregue`)
    await owner.shot('entregas-1360')
    const { deliveries } = await api('GET', `/units/${unit.id}/deliveries`)
    return deliveries.find((d) => d.customer?.name === bia).not_delivered_reason === 'cancelled'
  })
  await step('desativa o entregador do roteiro', async () => {
    await owner.go(`${base}/entregadores`)
    await owner.click(`Desativar ${courier}`)
    await owner.click('Desativar')
    await owner.page.waitForSelector(`[aria-label="Reativar ${courier}"]`, { timeout: TIMEOUT })
  })
  report(consoleErrors.length === 0, 'console sem erro inesperado', consoleErrors.slice(0, 3).join(' | '))
} catch (error) {
  emit('FALHOU', 'preparação', error.message.split('\n')[0])
} finally {
  await browser.close()
}
finish(failures ? 1 : 0)
