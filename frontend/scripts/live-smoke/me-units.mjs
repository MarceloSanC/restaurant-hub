#!/usr/bin/env node
/**
 * Roteiro de validação LIVE da Stage 2.1 (issue #9): unidades da sessão pelo `GET /me`.
 *
 * Para cada conta (dono, gerente, RH, funcionária), contra o backend e a SPA rodando:
 *   1. API: login + `GET /me` — a verdade do servidor sobre as unidades da conta.
 *   2. Navegador (Chrome headless, perfil novo por conta — sem storage herdado): entra pela
 *      tela de login, abre o seletor de unidade e compara os itens com o `GET /me`.
 *   3. Funções (quem não é dono): "Renomear" só aparece nas funções cujas unidades estão todas
 *      no `GET /me` (alcance do backend, ADR 0.0.0023 dele).
 *   4. "Minha escala": confere que a SPA chamou `GET /units/{u}/my-schedule` exatamente para
 *      as unidades do `GET /me`, que nenhuma resposta da API foi 403 e que o console não tem erro.
 *
 * Sem dependência: fala o Chrome DevTools Protocol pelo `WebSocket` nativo do Node (>= 22).
 * Não entra no CI (exige backend, Postgres e navegador) — é ferramenta de validação de Stage.
 * Pré-requisitos e uso: scripts/live-smoke/README.md.
 *
 * Variáveis de ambiente:
 *   LIVE_PASSWORD (obrigatória)     senha comum das contas de validação
 *   LIVE_OWNER, LIVE_MANAGER, LIVE_HR, LIVE_EMPLOYEE (obrigatórias)  e-mails das contas
 *   SPA_URL   (default http://localhost:5173)  — a SPA com VITE_USE_MOCK=false
 *   API_URL   (default http://localhost:8000)  — o backend
 *   CHROME_PATH (default: caminhos usuais do Chrome no Windows/macOS/Linux)
 *   LIVE_LOG  (opcional) arquivo onde gravar a saída OK/FALHOU
 *
 * Exit codes: 0 todas as verificações passaram · 1 alguma falhou · 2 erro de ambiente
 */
import { spawn } from 'node:child_process'
import { existsSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const SPA = (process.env.SPA_URL ?? 'http://localhost:5173').replace(/\/$/, '')
const API = (process.env.API_URL ?? 'http://localhost:8000').replace(/\/$/, '')
const PASSWORD = process.env.LIVE_PASSWORD
const ACCOUNTS = [
  { role: 'owner', label: 'dono', email: process.env.LIVE_OWNER, switcher: true },
  { role: 'manager', label: 'gerente', email: process.env.LIVE_MANAGER, switcher: true },
  { role: 'hr', label: 'RH', email: process.env.LIVE_HR, switcher: true },
  // O funcionário não tem seletor de unidade (só a própria escala): a verificação é a de "minha escala".
  { role: 'employee', label: 'funcionária', email: process.env.LIVE_EMPLOYEE, switcher: false },
]
const CHROME_CANDIDATES = [
  process.env.CHROME_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
].filter(Boolean)

const lines = []
let failures = 0
function report(ok, label, check, detail = '') {
  if (!ok) failures += 1
  const line = `${ok ? 'OK     ' : 'FALHOU '} ${label.padEnd(12)} ${check}${detail ? ` — ${detail}` : ''}`
  lines.push(line)
  console.log(line)
}
function fatal(message) {
  console.error(`live-smoke: ${message}`)
  process.exit(2)
}

const missing = ['LIVE_PASSWORD', 'LIVE_OWNER', 'LIVE_MANAGER', 'LIVE_HR', 'LIVE_EMPLOYEE'].filter((k) => !process.env[k])
if (missing.length) fatal(`faltam variáveis de ambiente: ${missing.join(', ')} (scripts/live-smoke/README.md)`)
const chromePath = CHROME_CANDIDATES.find((p) => existsSync(p))
if (!chromePath) fatal('Chrome não encontrado; informe CHROME_PATH')

// ── API ────────────────────────────────────────────────────────────────────
async function apiMe(email) {
  const login = await fetch(`${API}/api/v1/auth/login`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ email, password: PASSWORD }),
  })
  if (!login.ok) throw new Error(`login de ${email} na API respondeu ${login.status}`)
  const { access_token: token } = await login.json()
  const me = await fetch(`${API}/api/v1/me`, { headers: { authorization: `Bearer ${token}` } })
  if (!me.ok) throw new Error(`GET /me de ${email} respondeu ${me.status}`)
  const functions = await fetch(`${API}/api/v1/job-functions`, { headers: { authorization: `Bearer ${token}` } })
  return { ...(await me.json()), jobFunctions: functions.ok ? await functions.json() : [] }
}

// ── Chrome DevTools Protocol (mínimo) ─────────────────────────────────────
class Cdp {
  constructor(ws) {
    this.ws = ws
    this.seq = 0
    this.pending = new Map()
    this.listeners = []
    ws.addEventListener('message', (event) => {
      const msg = JSON.parse(event.data)
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id)
        this.pending.delete(msg.id)
        if (msg.error) reject(new Error(`${msg.error.message} (${msg.error.code})`))
        else resolve(msg.result)
      } else if (msg.method) {
        for (const listener of this.listeners) listener(msg)
      }
    })
  }
  send(method, params = {}, sessionId) {
    const id = ++this.seq
    this.ws.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }))
    return new Promise((resolve, reject) => this.pending.set(id, { resolve, reject }))
  }
  on(listener) {
    this.listeners.push(listener)
  }
}

const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/**
 * Fecha o Chrome e apaga o perfil temporário. No Windows o processo ainda segura arquivos do
 * perfil logo depois do `kill` (EPERM): espera a saída, tenta de novo e, se ainda falhar, só
 * avisa — a limpeza não pode derrubar o resumo nem o `LIVE_LOG` de uma corrida que passou.
 */
async function closeChrome(ws, chrome, profile) {
  ws.close()
  const exited = chrome.exitCode !== null ? Promise.resolve() : new Promise((resolve) => chrome.once('exit', resolve))
  chrome.kill()
  await Promise.race([exited, delay(5000)])
  try {
    rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 })
  } catch (error) {
    console.warn(`live-smoke: perfil temporário não removido (${profile}): ${error.code ?? error.message}`)
  }
}

async function launchChrome() {
  const profile = mkdtempSync(join(tmpdir(), 'rh-live-smoke-'))
  const port = 9300 + Math.floor(Math.random() * 500)
  const chrome = spawn(
    chromePath,
    ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--no-first-run', '--window-size=1360,900', 'about:blank'],
    { stdio: 'ignore' },
  )
  for (let i = 0; i < 50; i += 1) {
    try {
      const version = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json()
      const ws = new WebSocket(version.webSocketDebuggerUrl)
      await new Promise((resolve, reject) => {
        ws.addEventListener('open', resolve, { once: true })
        ws.addEventListener('error', reject, { once: true })
      })
      return { cdp: new Cdp(ws), close: () => closeChrome(ws, chrome, profile) }
    } catch {
      await delay(200)
    }
  }
  chrome.kill()
  fatal('o Chrome não abriu a porta de depuração')
}

/** Uma aba num contexto novo (storage vazio), com rede, console e exceções observados. */
async function openPage(cdp) {
  const { browserContextId } = await cdp.send('Target.createBrowserContext')
  const { targetId } = await cdp.send('Target.createTarget', { url: 'about:blank', browserContextId })
  const { sessionId } = await cdp.send('Target.attachToTarget', { targetId, flatten: true })
  const log = { responses: [], consoleErrors: [] }
  cdp.on((msg) => {
    if (msg.sessionId !== sessionId) return
    if (msg.method === 'Network.responseReceived') log.responses.push({ url: msg.params.response.url, status: msg.params.response.status })
    if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') {
      log.consoleErrors.push(msg.params.args.map((a) => a.value ?? a.description ?? '').join(' '))
    }
    if (msg.method === 'Runtime.exceptionThrown') log.consoleErrors.push(msg.params.exceptionDetails.text)
    if (msg.method === 'Log.entryAdded' && msg.params.entry.level === 'error') log.consoleErrors.push(msg.params.entry.text)
  })
  const send = (method, params) => cdp.send(method, params, sessionId)
  await Promise.all([send('Network.enable'), send('Runtime.enable'), send('Log.enable'), send('Page.enable')])
  const evaluate = async (expression) => {
    const { result, exceptionDetails } = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text)
    return result.value
  }
  const waitFor = async (expression, what, timeoutMs = 15000) => {
    const until = Date.now() + timeoutMs
    while (Date.now() < until) {
      // Nó do DOM não serializa por valor: vira `true`.
      const value = await evaluate(`(() => { const v = (${expression}); return v instanceof Node ? true : v })()`).catch(() => null)
      if (value) return value
      await delay(150)
    }
    throw new Error(`tempo esgotado esperando ${what}`)
  }
  /** Clique de mouse real no centro do elemento (o Radix abre menus no pointerdown). */
  const click = async (selectorExpression, what) => {
    const box = await waitFor(
      `(() => { const el = ${selectorExpression}; if (!el) return null; el.scrollIntoView({ block: 'center' }); const r = el.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 } })()`,
      what,
    )
    for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) {
      await send('Input.dispatchMouseEvent', { type, x: box.x, y: box.y, button: 'left', clickCount: 1 })
    }
  }
  const type = async (selector, text) => {
    await evaluate(`document.querySelector(${JSON.stringify(selector)}).focus()`)
    await send('Input.insertText', { text })
  }
  const goto = (url) => send('Page.navigate', { url })
  return { log, evaluate, waitFor, click, type, goto, close: () => cdp.send('Target.disposeBrowserContext', { browserContextId }) }
}

const byRoleName = (role, name) =>
  `[...document.querySelectorAll('[role="${role}"], ${role === 'button' ? 'button' : role}')].find((el) => el.getAttribute('aria-label') === ${JSON.stringify(name)} || el.textContent.trim() === ${JSON.stringify(name)})`

const sameSet = (a, b) => a.length === b.length && [...a].sort().join('|') === [...b].sort().join('|')

// ── Roteiro ───────────────────────────────────────────────────────────────
async function runAccount(cdp, account) {
  const { label, email } = account
  let me
  try {
    me = await apiMe(email)
    report(me.role === account.role, label, `GET /me: papel ${me.role}`, `${me.units.length} unidade(s): ${me.units.map((u) => u.name).join(', ') || '—'}`)
  } catch (error) {
    report(false, label, 'GET /me pela API', error.message)
    return
  }
  const expectedNames = me.units.map((u) => u.name)
  const expectedIds = me.units.map((u) => u.id)

  const page = await openPage(cdp)
  try {
    await page.goto(`${SPA}/login`)
    await page.waitFor(`document.querySelector('#email')`, 'a tela de login')
    await page.type('#email', email)
    await page.type('#password', PASSWORD)
    await page.click(`[...document.querySelectorAll('button[type="submit"]')].find((b) => b.textContent.includes('Entrar'))`, 'o botão Entrar')
    await page.waitFor(`!location.pathname.startsWith('/login') && document.querySelector('main')`, 'sair da tela de login')
    report(true, label, 'entra pela tela de login (modo live)')

    if (account.switcher) {
      await page.click(byRoleName('button', 'Trocar de unidade'), 'o seletor de unidade')
      const items = await page.waitFor(
        `(() => { const items = [...document.querySelectorAll('[role="menuitem"]')]; return items.length ? items.map((i) => i.querySelector('span.flex-1')?.textContent ?? i.textContent) : null })()`,
        'os itens do seletor',
      )
      report(
        JSON.stringify(items) === JSON.stringify(expectedNames),
        label,
        'seletor de unidade = unidades do GET /me, na mesma ordem',
        `seletor: [${items.join(', ')}] · /me: [${expectedNames.join(', ')}]`,
      )
      await page.evaluate(`document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))`)
    } else {
      const hasSwitcher = await page.evaluate(`Boolean(${byRoleName('button', 'Trocar de unidade')})`)
      report(!hasSwitcher, label, 'sem seletor de unidade (papel sem tela de unidade)')
    }

    if (account.switcher && account.role !== 'owner') {
      // Alcance de função medido sobre as unidades do GET /me (antes: diretório local do restaurante).
      const visible = new Set(expectedIds)
      const reach = (f) => !f.all_units && f.unit_ids.every((id) => visible.has(id))
      await page.goto(`${SPA}/funcoes`)
      await page.waitFor(`document.querySelector('table td')`, 'a tabela de funções')
      await delay(300)
      const shown = await page.evaluate(
        `[...document.querySelectorAll('button[aria-label^="Renomear "]')].map((b) => b.getAttribute('aria-label').slice('Renomear '.length))`,
      )
      const expected = me.jobFunctions.filter(reach).map((f) => f.name)
      report(
        sameSet(shown, expected),
        label,
        'Renomear só nas funções ao alcance (unidades do GET /me)',
        `${shown.length} com Renomear de ${me.jobFunctions.length} função(ões)`,
      )
    }

    // Minha escala: esta semana e a próxima (a SPA compõe uma chamada por unidade e semana).
    const before = page.log.responses.length
    await page.goto(`${SPA}/minha-escala`)
    const shiftsByWeek = []
    for (const week of ['esta semana', 'próxima semana']) {
      if (week === 'próxima semana') await page.click(byRoleName('button', 'Próxima semana'), 'o botão Próxima semana')
      await page.waitFor(
        `document.querySelector('h1')?.textContent === 'Minha escala' && !document.querySelector('[aria-busy="true"]') && (document.querySelector('ol[aria-label="Turnos da semana"]') || [...document.querySelectorAll('h2, h3, p')].some((el) => /escalado|Nenhum turno/.test(el.textContent)))`,
        `a minha escala (${week}) carregar`,
      )
      await delay(500)
      const count = await page.evaluate(`document.querySelectorAll('ol[aria-label="Turnos da semana"] > li').length`)
      shiftsByWeek.push(`${week}: ${count} dia(s) com turno`)
    }
    const calls = page.log.responses.slice(before).filter((r) => r.url.startsWith(`${API}/api/v1/units/`) && /\/my-schedule\?/.test(r.url))
    const calledUnits = [...new Set(calls.map((r) => r.url.match(/\/units\/([^/]+)\/my-schedule/)?.[1]))]
    report(
      sameSet(calledUnits, expectedIds),
      label,
      'minha escala chama a rota só nas unidades do GET /me',
      `${calls.length} chamada(s) em ${calledUnits.length} unidade(s)`,
    )
    report(true, label, 'minha escala renderiza', shiftsByWeek.join(' · '))

    const forbidden = page.log.responses.filter((r) => r.url.startsWith(API) && r.status === 403)
    report(forbidden.length === 0, label, 'nenhuma resposta 403 da API na sessão', forbidden.map((r) => r.url.replace(API, '')).join(', '))
    report(page.log.consoleErrors.length === 0, label, 'console sem erro', page.log.consoleErrors.slice(0, 3).join(' | '))
  } catch (error) {
    const where = await page
      .evaluate(`location.pathname + ' · ' + (document.body?.innerText ?? '').replace(/\\s+/g, ' ').slice(0, 160)`)
      .catch(() => '?')
    report(false, label, 'passeio no navegador', `${error.message} (em ${where})`)
  } finally {
    await page.close()
  }
}

const started = new Date()
console.log(`live-smoke me-units — SPA ${SPA} · API ${API} · ${started.toISOString()}`)
const spa = await fetch(SPA).catch(() => null)
if (!spa?.ok) fatal(`a SPA não respondeu em ${SPA} (rode VITE_USE_MOCK=false npm run dev)`)
const { cdp, close } = await launchChrome()
try {
  for (const account of ACCOUNTS) await runAccount(cdp, account)
} finally {
  await close()
}
const summary = `${lines.length - failures}/${lines.length} verificações OK`
console.log(summary)
if (process.env.LIVE_LOG) {
  writeFileSync(
    process.env.LIVE_LOG,
    [`live-smoke me-units — SPA ${SPA} · API ${API} · ${started.toISOString()}`, ...lines, summary, ''].join('\n'),
  )
}
process.exit(failures ? 1 : 0)
