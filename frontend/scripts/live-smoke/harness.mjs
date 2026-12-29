/**
 * O que os roteiros LIVE desta pasta têm em comum: variáveis, saída `OK`/`FALHOU`, a API pelo lado da
 * equipe e uma pessoa logada pela tela. Não é um roteiro; os anteriores à issue #462 trazem a sua cópia.
 */
import { exec } from 'node:child_process'
import { existsSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { parseArgs } from 'node:util'
import puppeteer from 'puppeteer-core'

const { values: args } = parseArgs({ options: { out: { type: 'string' }, shots: { type: 'string' } } })
const SPA = (process.env.SPA_URL ?? 'http://localhost:5173').replace(/\/$/, '')
const API = `${(process.env.API_URL ?? 'http://localhost:8000').replace(/\/$/, '')}/api/v1`
export const TIMEOUT = Number(process.env.LIVE_TIMEOUT_MS ?? 15000)
export const PHONE = { width: 375, height: 812, isMobile: true, hasTouch: true }
export const DESKTOP = { width: 1280, height: 800 }

const lines = []
let failures = 0
export function emit(status, check, detail = '') {
  if (status === 'FALHOU') failures += 1
  const line = `${status.padEnd(7)} ${check}${detail ? ` — ${detail}` : ''}`
  lines.push(line)
  console.log(line)
}
const finish = (code) => {
  if (args.out) writeFileSync(args.out, [...lines, ''].join('\n'))
  process.exit(code)
}
export const fatal = (message) => {
  emit('ERRO', message)
  finish(2)
}
export async function step(check, run) {
  try {
    await run()
    emit('OK', check)
  } catch (error) {
    emit('FALHOU', check, error.message.split('\n')[0])
  }
}
export const expect = (condition, detail) => {
  if (!condition) throw new Error(detail)
}

/** Roda um comando do ambiente (shell), com `input` na entrada. Assíncrono: parar o Node derruba as conexões com a API. */
export const command = (line, input = '') =>
  new Promise((resolve, reject) => {
    const child = exec(line, (error, stdout, stderr) => (error ? reject(new Error(`${line}: ${(stderr || error.message).trim().split('\n').at(-1)}`)) : resolve(stdout)))
    child.stdin.end(input)
  })

/** Uma conta na API, com o token dela. Texto no corpo é XML (a nota) ou CSV (a venda). */
export async function account(email) {
  let token = null
  async function api(method, path, body) {
    const raw = typeof body === 'string'
    const type = !raw ? 'application/json' : body.startsWith('<') ? 'application/xml' : 'text/csv'
    const response = await fetch(`${API}${path}`, {
      method,
      headers: { 'Content-Type': type, ...(token && { Authorization: `Bearer ${token}` }) },
      body: body === undefined || raw ? body : JSON.stringify(body),
    })
    const text = await response.text()
    if (!response.ok) throw new Error(`${method} ${path} → ${response.status} ${text.slice(0, 160)}`)
    return text ? JSON.parse(text) : null
  }
  token = (await api('POST', '/auth/login', { email, password: process.env.LIVE_PASSWORD })).access_token
  return api
}

/** Confere o ambiente, abre o Chrome, roda `body(visit)` e fecha com o resumo e o código de saída. */
export async function smoke(name, needs, body) {
  emit('', `live-smoke ${name} — SPA ${SPA} · API ${API} · ${new Date().toISOString()}`)
  const missing = ['LIVE_PASSWORD', ...needs].filter((variable) => !process.env[variable])
  if (missing.length > 0) fatal(`faltam ${missing.join(', ')}`)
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

  const browser = await puppeteer.launch({ executablePath: chrome, headless: true, args: ['--no-first-run', '--no-default-browser-check'] })
  const problems = []
  try {
    await body((email, viewport) => visit(browser, problems, viewport, email))
  } catch (error) {
    emit('FALHOU', 'roteiro até o fim', error.message.split('\n')[0])
  }
  await step('console sem erro', async () => expect(problems.length === 0, problems.join(' | ')))
  await browser.close()
  emit('', failures === 0 ? 'nenhuma falha' : `${failures} falha(s)`)
  finish(failures === 0 ? 0 : 1)
}

/** Uma pessoa no seu próprio navegador e as ações pelo que ela lê; com `email`, já logada pela tela. */
async function visit(browser, problems, viewport, email) {
  const page = await (await browser.createBrowserContext()).newPage()
  await page.setViewport(viewport)
  await page.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: 'light' }])
  page.on('pageerror', (error) => problems.push(error.message))
  page.on('console', (message) => {
    // Recusa esperada do servidor aparece no console do navegador.
    if (message.type() === 'error' && !/Failed to load resource/.test(message.text())) problems.push(message.text())
  })
  const go = (path) => page.goto(path.startsWith('http') ? path : `${SPA}${path}`, { waitUntil: 'domcontentloaded' })
  const text = () => page.evaluate(() => document.body.innerText.replace(/\s+/g, ' '))
  /** Espera o texto aparecer (ou sumir, com `gone`). */
  const must = async (pattern, { gone = false } = {}) => {
    await page
      .waitForFunction(
        (source, flags, absent) => new RegExp(source, flags).test(document.body.innerText.replace(/\s+/g, ' ')) !== absent,
        { timeout: TIMEOUT },
        pattern.source,
        pattern.flags,
        gone,
      )
      .catch(async () => {
        throw new Error(`esperava ${gone ? 'sumir ' : ''}${pattern} e a tela diz: ${(await text()).slice(-400)}`)
      })
  }
  /** Clica no botão ou link pelo nome acessível, com o diálogo aberto na frente do resto. */
  const click = async (name) => {
    const handle = await page
      .waitForFunction(
        (wanted) => {
          const dialogs = document.querySelectorAll('[role="alertdialog"], [role="dialog"]')
          const scope = dialogs[dialogs.length - 1] ?? document
          return [...scope.querySelectorAll('button, a')].find(
            (el) => (el.getAttribute('aria-label') ?? el.textContent.trim()) === wanted && !el.disabled,
          )
        },
        { timeout: TIMEOUT },
        name,
      )
      .catch(() => {
        throw new Error(`não achou o botão “${name}”`)
      })
    // O aviso de sucesso cobre o pé da tela por alguns segundos: insiste até ele sair.
    for (const until = Date.now() + TIMEOUT; ; await new Promise((resolve) => setTimeout(resolve, 500))) {
      await handle.evaluate((el) => el.scrollIntoView({ block: 'center' }))
      try {
        return await handle.click()
      } catch (error) {
        if (!/covered/.test(error.message) || Date.now() > until) throw error
      }
    }
  }
  /** Troca o valor de um campo. */
  const fill = async (selector, value) => {
    const field = await page.waitForSelector(selector, { timeout: TIMEOUT })
    await field.evaluate((el) => el.select())
    await page.keyboard.press('Backspace')
    await field.type(value)
  }
  /** Escolhe a opção de um `<select>` pelo texto. */
  const pick = async (selector, label) => {
    await page.waitForFunction(
      (s, l) => [...(document.querySelector(s)?.options ?? [])].some((option) => option.text === l),
      { timeout: TIMEOUT },
      selector,
      label,
    )
    await page.select(selector, await page.$eval(selector, (el, l) => [...el.options].find((option) => option.text === l).value, label))
  }
  /** A tela não rola para o lado, e nenhum botão nem link fica cortado ou escondido na rolagem de uma tabela. */
  const fits = async () => {
    const problem = await page.evaluate(() => {
      const width = document.documentElement.clientWidth
      if (document.documentElement.scrollWidth > width) return `a tela rola para o lado: ${document.documentElement.scrollWidth} px`
      const out = [...document.querySelectorAll('main button, main a, [role="dialog"] button, [role="alertdialog"] button')].find((el) => {
        const box = el.getBoundingClientRect()
        return box.width > 0 && (box.left < 0 || box.right > width + 1)
      })
      return out ? `fora da tela: “${out.getAttribute('aria-label') ?? out.textContent.trim()}”` : null
    })
    expect(problem === null, problem)
  }
  /** O texto aparece inteiro, sem reticências, em todo lugar em que está. */
  const whole = async (wanted) => {
    const cut = await page.evaluate(
      (value) => [...document.querySelectorAll('main *, [role="dialog"] *, [role="menu"] *')].filter((el) => el.children.length === 0 && el.textContent.includes(value)).some((el) => el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).textOverflow === 'ellipsis'),
      wanted,
    )
    expect(!cut, `“${wanted}” aparece cortado`)
  }
  /** O nome acessível do que está com o foco. */
  const focused = () => page.evaluate(() => document.activeElement?.getAttribute('aria-label') ?? document.activeElement?.textContent.trim() ?? '')
  const focusReturns = (name) =>
    page
      .waitForFunction(
        (wanted) => (document.activeElement?.getAttribute('aria-label') ?? document.activeElement?.textContent.trim()) === wanted,
        { timeout: TIMEOUT },
        name,
      )
      .catch(async () => {
        throw new Error(`o foco devia voltar a “${name}” e está em “${(await focused()).slice(0, 60)}”`)
      })
  const shot = async (name) => args.shots && page.screenshot({ path: join(args.shots, `${name}.png`), fullPage: true })

  if (email) {
    await go('/login')
    await fill('#email', email)
    await fill('#password', process.env.LIVE_PASSWORD)
    await page.click('form button[type="submit"]')
    await page.waitForFunction(() => !location.pathname.startsWith('/login') && document.querySelector('main h1'), { timeout: TIMEOUT })
  }
  return { page, go, text, must, click, fill, pick, fits, whole, focusReturns, shot }
}
