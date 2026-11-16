#!/usr/bin/env node
/**
 * Cria uma worktree git pronta para uma branch nova — port do
 * `restaurant-hub/scripts/worktree-new.py` para o frontend.
 *
 *   1. Valida o nome da branch contra CONVENTIONS §4
 *      (`<tipo>/<num-issue>-<slug>` ou Stage `<tipo>/<num-issue>-<N-M>-<slug>`, kebab-case ASCII).
 *   2. Cria a worktree em `../<repo>-worktrees/<branch-com-hifens>/` saindo da base
 *      (default `develop`; `main` para `hotfix/`; `--base <ref>` para sub-branch de Stage).
 *      Com remoto configurado usa `origin/<base>`; sem remoto, a branch local.
 *   3. Copia `.env.local` do checkout principal, se existir.
 *   4. Roda `npm ci` na worktree (cada uma tem o seu `node_modules` — o `tsc -b` guarda
 *      estado de build lá dentro, então compartilhar quebraria o build incremental).
 *
 * O checkout principal fica livre em `develop`: toda branch nasce numa worktree criada
 * por este script (GIT-WORKFLOW do backend, §"Branches em execução").
 *
 * Uso:
 *   node scripts/worktree-new.mjs feat/12-2-1-employee-import
 *   node scripts/worktree-new.mjs feat/1-1-1-spa-v1-staff --base feat/1-1-1-spa-v1
 *   node scripts/worktree-new.mjs fix/57-timeout --no-setup
 *
 * Exit codes: 0 criada · 1 validação falhou · 2 erro de git/npm
 */
import { execFileSync } from 'node:child_process'
import { copyFileSync, existsSync, mkdirSync } from 'node:fs'
import { basename, dirname, join, resolve } from 'node:path'

const BRANCH_RE = /^(feat|fix|refactor|docs|chore|test|perf|hotfix)\/(\d+)-([a-z0-9]+(?:-[a-z0-9]+)*)$/

function git(cwd, ...args) {
  return execFileSync('git', ['-C', cwd, ...args], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }).trim()
}

function fail(code, message) {
  console.error(`worktree-new: ${message}`)
  process.exit(code)
}

const args = process.argv.slice(2)
const branch = args.find((a) => !a.startsWith('--') && args[args.indexOf(a) - 1] !== '--base')
const baseIndex = args.indexOf('--base')
const noSetup = args.includes('--no-setup')

if (!branch) fail(1, 'informe a branch: node scripts/worktree-new.mjs <tipo>/<issue>-<slug> [--base <ref>] [--no-setup]')
if (!BRANCH_RE.test(branch)) {
  fail(1, `nome de branch inválido: '${branch}'. Formato: <tipo>/<num-issue>-<slug> em kebab-case ASCII (CONVENTIONS §4).`)
}

// Checkout principal = pai do diretório git comum, mesmo rodando de dentro de outra worktree.
let mainRoot
try {
  mainRoot = dirname(resolve(process.cwd(), git(process.cwd(), 'rev-parse', '--path-format=absolute', '--git-common-dir')))
} catch {
  fail(2, 'este diretório não é um repositório git')
}

const defaultBase = branch.startsWith('hotfix/') ? 'main' : 'develop'
const requested = baseIndex >= 0 ? args[baseIndex + 1] : defaultBase
if (!requested) fail(1, '--base exige uma referência')

function refExists(ref) {
  try {
    git(mainRoot, 'rev-parse', '--verify', '--quiet', `${ref}^{commit}`)
    return true
  } catch {
    return false
  }
}

try {
  git(mainRoot, 'rev-parse', '--verify', '--quiet', `refs/heads/${branch}`)
  fail(1, `a branch '${branch}' já existe`)
} catch {
  /* não existe: segue */
}

const hasRemote = git(mainRoot, 'remote').split('\n').includes('origin')
const base = hasRemote && refExists(`origin/${requested}`) ? `origin/${requested}` : requested
if (!refExists(base)) fail(1, `base não encontrada: '${base}'`)
if (!hasRemote) console.warn('worktree-new: repositório sem remoto `origin` — usando a base local e pulando a conferência de issue.')

const target = join(dirname(mainRoot), `${basename(mainRoot)}-worktrees`, branch.replace(/\//g, '-'))
if (existsSync(target)) fail(1, `o diretório já existe: ${target}`)
mkdirSync(dirname(target), { recursive: true })

try {
  git(mainRoot, 'worktree', 'add', '-b', branch, target, base)
} catch (error) {
  fail(2, `git worktree add falhou: ${error.stderr ?? error.message}`)
}

const envLocal = join(mainRoot, '.env.local')
if (existsSync(envLocal)) copyFileSync(envLocal, join(target, '.env.local'))

if (!noSetup) {
  try {
    execFileSync(process.platform === 'win32' ? 'npm.cmd' : 'npm', ['ci', '--no-fund', '--no-audit'], {
      cwd: target,
      stdio: 'inherit',
      shell: process.platform === 'win32',
    })
  } catch {
    fail(2, `npm ci falhou em ${target} (a worktree foi criada; rode npm ci nela manualmente)`)
  }
}

console.log(`worktree-new: pronta em ${target} (branch ${branch}, base ${base})`)
