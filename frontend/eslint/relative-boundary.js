import path from 'node:path'

const SRC = path.resolve(import.meta.dirname, '../src')
/** Camadas em que cada pasta é um módulo à parte; nas outras, a camada inteira é um módulo só. */
const SLICED = new Set(['features', 'entities'])
/** A raiz de composição (`main.tsx`, `App.tsx`) fica solta em `src/` e monta as camadas. */
const ROOT = '.'

/** O módulo dono do arquivo: `features/hub`, `entities/staff`, `shared`… `null` fora de `src/`. */
function moduleOf(file) {
  const relative = path.relative(SRC, file)
  if (relative.startsWith('..') || path.isAbsolute(relative)) return null
  const [layer, slice, ...rest] = relative.split(path.sep)
  if (slice === undefined) return path.extname(layer) || layer === 'App' ? ROOT : layer
  if (!SLICED.has(layer)) return layer
  return rest.length > 0 || !path.extname(slice) ? `${layer}/${slice}` : layer
}

const within = (file, folder) => file === folder || file.startsWith(folder + path.sep)
const API = path.join(SRC, 'shared', 'api')

/**
 * Import relativo só dentro do próprio módulo. As fronteiras de `eslint.config.js` casam com o alias
 * `@/`; o relativo passaria por fora delas. Obrigado a usar o alias para sair do módulo, todo import
 * entre camadas volta a ser visto por elas (LAYOUT §2, ADR 0.0.0008).
 */
export default {
  meta: {
    type: 'problem',
    schema: [],
    messages: {
      crossing: 'Import relativo só dentro de {{ from }}/. Para {{ to }}, use o alias @/, que é o que as fronteiras de camada conferem (LAYOUT §2).',
      generated: 'Importe tipos de @/shared/api/schema — o arquivo gerado é reescrito pelo gen:api (LAYOUT §4).',
    },
  },
  create(context) {
    const from = moduleOf(context.filename)
    if (from === null || from === ROOT) return {}

    const check = (node, source) => {
      if (typeof source !== 'string' || !/^\.\.?(\/|$)/.test(source)) return
      const target = path.resolve(path.dirname(context.filename), source)
      const to = moduleOf(target)
      if (to !== from) {
        const name = to === ROOT ? 'a raiz de src/' : (to ?? 'fora de src/')
        context.report({ node, messageId: 'crossing', data: { from, to: name } })
      } else if (within(target, path.join(API, 'generated')) && !within(context.filename, API)) {
        context.report({ node, messageId: 'generated' })
      }
    }
    const declaration = (node) => check(node, node.source?.value)
    return {
      ImportDeclaration: declaration,
      ExportNamedDeclaration: declaration,
      ExportAllDeclaration: declaration,
      ImportExpression: declaration,
      TSImportType: declaration,
    }
  },
}
