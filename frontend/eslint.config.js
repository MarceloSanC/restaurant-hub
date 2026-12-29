import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'
import { defineConfig, globalIgnores } from 'eslint/config'

/**
 * Fronteiras de camada — fonte única: docs/LAYOUT.md §2 (ADR 0.0.0001).
 *
 *   app  →  features  →  entities  →  shared
 *   mocks → shared            (dev/QA; instalado pelo app via porta de transporte)
 *
 * Cada camada só importa as que estão à sua direita. Uma feature não importa outra
 * feature (a composição entre features acontece no `app/`), e ninguém fora de
 * `shared/api` importa os tipos gerados direto — o app lê tipos de `@/shared/api/schema`.
 */
const GENERATED = {
  group: ['@/shared/api/generated/*'],
  message: 'Importe tipos de @/shared/api/schema — o arquivo gerado é reescrito pelo gen:api (LAYOUT §4).',
}
const deny = (layers, why) => ({
  group: layers.flatMap((l) => [`@/${l}`, `@/${l}/*`]),
  message: why,
})
const DEEP_ENTITY = {
  group: ['@/entities/*/*'],
  message: 'Importe uma entity pelo seu index público (@/entities/<nome>), não por arquivo interno (LAYOUT §2).',
}
/** A página do cliente na mesa é pública: nada da equipe pode entrar no pacote dela (ADR 11.2.0001). */
const PUBLIC_PAGE = {
  regex:
    '^@/mocks|^@/entities/(?!table-orders$)|^@/features/(?!table-page$)|^react-router|/providers$|/router$|^@/shared/ui/(misc|not-found-page)$',
  message: 'A página do cliente na mesa é pública e não leva sessão, roteador nem telas da equipe (ADR 11.2.0001).',
}

export default defineConfig([
  globalIgnores(['dist', 'coverage', 'src/shared/api/generated/**']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      globals: globals.browser,
    },
    rules: {
      '@typescript-eslint/no-unused-vars': ['error', { argsIgnorePattern: '^_', varsIgnorePattern: '^_' }],
      'no-console': ['warn', { allow: ['warn', 'error'] }],
    },
  },
  {
    files: ['src/shared/**/*.{ts,tsx}'],
    ignores: ['src/shared/api/**'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [
        deny(['app', 'features', 'entities', 'mocks'], 'shared/ é a base: não conhece app, features, entities nem mocks (LAYOUT §2).'),
        GENERATED,
      ] }],
    },
  },
  {
    files: ['src/shared/api/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [
        deny(['app', 'features', 'entities', 'mocks'], 'shared/ é a base: não conhece app, features, entities nem mocks (LAYOUT §2).'),
      ] }],
    },
  },
  {
    files: ['src/entities/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [
        deny(['app', 'features', 'mocks'], 'entities/ só importa shared/ e o index de outra entity (LAYOUT §2).'),
        DEEP_ENTITY,
        GENERATED,
      ] }],
    },
  },
  {
    files: ['src/features/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [
        deny(['app', 'features', 'mocks'], 'Uma feature não importa app, mocks nem outra feature — use imports relativos dentro da própria feature e componha features no app/ (LAYOUT §2).'),
        DEEP_ENTITY,
        GENERATED,
      ] }],
    },
  },
  {
    files: ['src/features/table-page/**/*.{ts,tsx}', 'src/app/TableApp.tsx'],
    ignores: ['**/*.test.{ts,tsx}'],
    rules: { 'no-restricted-imports': ['error', { patterns: [PUBLIC_PAGE, GENERATED] }] },
  },
  {
    files: ['src/entities/table-orders/**/*.{ts,tsx}'],
    ignores: ['**/*.test.{ts,tsx}'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [
        deny(['app', 'features', 'mocks'], 'entities/ só importa shared/ e o index de outra entity (LAYOUT §2).'),
        PUBLIC_PAGE,
        GENERATED,
      ] }],
    },
  },
  {
    files: ['src/mocks/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [
        deny(['app', 'features', 'entities'], 'mocks/ simula o backend: só importa shared/ (LAYOUT §2).'),
        GENERATED,
      ] }],
    },
  },
  {
    files: ['src/app/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [GENERATED, DEEP_ENTITY] }],
    },
  },
  {
    // Fast refresh é conveniência de DEV para PÁGINAS. Provedores (Provider + hook) e
    // primitivas com variantes CVA exportam não-componentes por desenho.
    files: ['src/shared/**/*.{ts,tsx}', 'src/entities/**/*.{ts,tsx}', 'src/app/**/*.{ts,tsx}'],
    rules: { 'react-refresh/only-export-components': 'off' },
  },
  {
    // Arquivos de teste podem exportar helpers e componentes de teste livremente.
    files: ['**/*.test.{ts,tsx}', 'src/test/**'],
    rules: { 'react-refresh/only-export-components': 'off' },
  },
])
