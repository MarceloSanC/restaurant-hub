import { coverageConfigDefaults, defineConfig, mergeConfig } from 'vitest/config'
import viteConfig from './vite.config.ts'

// Herda transform, plugins (React) e o alias `@ → src` do vite.config, adicionando só
// a configuração de teste (jsdom + setup + cobertura v8).
export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      environment: 'jsdom',
      globals: false,
      setupFiles: ['./src/test/setup.ts'],
      css: false,
      testTimeout: 15_000,
      coverage: {
        provider: 'v8',
        reporter: ['text-summary', 'html', 'lcov'],
        reportsDirectory: './coverage',
        // Gate GLOBAL (ADR 0.0.0005): mede a árvore inteira, então arquivo novo sem teste
        // conta 0% e reprova. Diferente do erp-intel, o shell, a sessão e as primitivas
        // NÃO ficam de fora — são exatamente as peças mais reutilizadas.
        include: ['src/**/*.{ts,tsx}'],
        thresholds: {
          statements: 80,
          branches: 75,
          functions: 75,
          lines: 80,
        },
        exclude: [
          ...coverageConfigDefaults.exclude,
          'src/test/**',
          'src/main.tsx',
          'src/shared/api/generated/**',
          '**/*.d.ts',
          // Dados de semente do mock: fixtures sem lógica.
          'src/mocks/seed/**',
        ],
      },
    },
  }),
)
