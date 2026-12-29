import { ESLint } from 'eslint'
import { describe, expect, it } from 'vitest'

/** Prova das fronteiras com a configuração de verdade: o arquivo não precisa existir, só o caminho dele. */
const eslint = new ESLint({ cwd: import.meta.dirname })

async function rulesBrokenBy(filePath, code) {
  const [result] = await eslint.lintText(`${code}\n`, { filePath })
  expect(result.messages.filter((m) => m.fatal || m.ruleId === null)).toEqual([])
  return result.messages.filter((m) => m.severity === 2).map((m) => m.ruleId)
}

const RELATIVE = 'boundaries/relative'
const ALIAS = 'no-restricted-imports'

describe('fronteiras de camada no lint', () => {
  it.each([
    ['feature → outra feature', 'src/features/hub/x.ts', "export { a } from '../employees'"],
    ['feature → arquivo de outra feature', 'src/features/hub/components/x.ts', "export { a } from '../../employees/api/employees'"],
    ['feature → app', 'src/features/hub/x.ts', "export { a } from '../../app/router'"],
    ['feature → entity', 'src/features/hub/x.ts', "export { a } from '../../entities/staff/api'"],
    ['feature → shared', 'src/features/hub/x.ts', "export { a } from '../../shared/lib/format'"],
    ['feature → index das features', 'src/features/hub/x.ts', "export { a } from '..'"],
    ['entity → outra entity', 'src/entities/staff/x.ts', "export { a } from '../users/api'"],
    ['entity → mocks', 'src/entities/staff/x.ts', "export { a } from '../../mocks'"],
    ['shared → entity', 'src/shared/lib/x.ts', "export { a } from '../../entities/staff'"],
    ['mocks → app', 'src/mocks/handlers/x.ts', "export { a } from '../../app/router'"],
    ['app → feature', 'src/app/layout/x.ts', "export { a } from '../../features/hub/api'"],
    ['app → raiz de src', 'src/app/x.ts', "export { a } from '../App'"],
    ['volta pelo próprio caminho', 'src/features/hub/x.ts', "export { a } from './../../features/employees'"],
    ['para fora de src', 'src/features/hub/x.ts', "export { a } from '../../../vite.config'"],
    ['import com valor', 'src/features/hub/x.ts', "import { a } from '../employees'\nexport const b = a"],
    ['import só de tipo', 'src/features/hub/x.ts', "import type { A } from '../employees'\nexport type B = A"],
    ['tipo em linha', 'src/features/hub/x.ts', "export type B = import('../employees').A"],
    ['export *', 'src/features/hub/x.ts', "export * from '../employees'"],
    ['import() dinâmico', 'src/features/hub/x.ts', "export const load = () => import('../employees')"],
    ['gerado, dentro de shared', 'src/shared/lib/x.ts', "export type { paths } from '../api/generated/types'"],
    ['teste também', 'src/features/hub/x.test.ts', "export { a } from '../../mocks/db'"],
  ])('barra o relativo que sai do módulo: %s', async (_, file, code) => {
    expect(await rulesBrokenBy(file, code)).toEqual([RELATIVE])
  })

  it.each([
    ['na feature', 'src/features/hub/components/x.ts', "export { a } from '../api'\nexport { b } from './y'"],
    ['na entity', 'src/entities/staff/x.ts', "export { a } from './api'"],
    ['no index da própria feature', 'src/features/hub/components/x.ts', "export { a } from '..'"],
    ['em shared, entre pastas', 'src/shared/ui/x.ts', "export { a } from '../lib/format'"],
    ['no app', 'src/app/layout/x.ts', "export { a } from '../navigation'"],
    ['o gerado, em shared/api', 'src/shared/api/x.ts', "export type { paths } from './generated/types'"],
    ['a raiz monta as camadas', 'src/main.tsx', "export { a } from './app/providers'"],
  ])('aceita o relativo dentro do módulo: %s', async (_, file, code) => {
    expect(await rulesBrokenBy(file, code)).toEqual([])
  })

  it.each([
    ['feature → outra feature', 'src/features/hub/x.ts', "export { a } from '@/features/employees'"],
    ['entity por dentro', 'src/features/hub/x.ts', "export { a } from '@/entities/staff/api'"],
    ['entity → mocks', 'src/entities/staff/x.ts', "export { a } from '@/mocks'"],
    ['shared → raiz do app', 'src/shared/lib/x.ts', "export { a } from '@/App'"],
  ])('o alias continua conferido pelas regras de camada: %s', async (_, file, code) => {
    expect(await rulesBrokenBy(file, code)).toEqual([ALIAS])
  })
})

describe('cliente HTTP no lint', () => {
  const code = "import { apiFetch as call } from '@/shared/api/client'\nexport const me = () => call('/me')"

  it.each(['src/features/hub/api.ts', 'src/entities/hub/api.ts', 'src/app/x.ts'])('%s não chama rota sem o contrato', async (file) => {
    expect(await rulesBrokenBy(file, code)).toEqual(['no-restricted-syntax'])
  })

  it('o teste pode', async () => {
    expect(await rulesBrokenBy('src/features/hub/api.test.ts', code)).toEqual([])
  })
})
