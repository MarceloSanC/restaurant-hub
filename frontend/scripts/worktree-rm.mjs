#!/usr/bin/env node
/**
 * Remove a worktree de uma branch já integrada e apaga a branch local.
 * Recusa se a branch tiver commits que a base (`--into`, default `develop`) não contém.
 *
 * Uso: node scripts/worktree-rm.mjs <branch> [--into <ref>]
 */
import { execFileSync } from 'node:child_process'
import { basename, dirname, join, resolve } from 'node:path'

function git(cwd, ...args) {
  return execFileSync('git', ['-C', cwd, ...args], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }).trim()
}

function fail(code, message) {
  console.error(`worktree-rm: ${message}`)
  process.exit(code)
}

const args = process.argv.slice(2)
const intoIndex = args.indexOf('--into')
const into = intoIndex >= 0 ? args[intoIndex + 1] : 'develop'
const branch = args.find((a, i) => !a.startsWith('--') && i !== intoIndex + 1)
if (!branch) fail(1, 'informe a branch: node scripts/worktree-rm.mjs <branch> [--into <ref>]')

const mainRoot = dirname(resolve(process.cwd(), git(process.cwd(), 'rev-parse', '--path-format=absolute', '--git-common-dir')))
const target = join(dirname(mainRoot), `${basename(mainRoot)}-worktrees`, branch.replace(/\//g, '-'))

const ahead = git(mainRoot, 'rev-list', '--count', `${into}..${branch}`)
if (ahead !== '0') fail(1, `'${branch}' tem ${ahead} commit(s) fora de '${into}' — integre antes de remover`)

try {
  git(mainRoot, 'worktree', 'remove', target)
  git(mainRoot, 'branch', '-d', branch)
} catch (error) {
  fail(2, `falhou: ${error.stderr ?? error.message}`)
}
console.log(`worktree-rm: removida ${target} e a branch ${branch}`)
