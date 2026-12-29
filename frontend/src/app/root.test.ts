import { expect, it } from 'vitest'
import App from '../App'
import { loadRoot } from './root'
import TableApp from './TableApp'

it('só /mesa abre a página do cliente; o resto é a SPA da equipe', async () => {
  for (const path of ['/mesa', '/mesa/']) expect(await loadRoot(path)).toBe(TableApp)
  for (const path of ['/', '/mesas', '/mesa/1', `/u/abc/mesas`]) expect(await loadRoot(path)).toBe(App)
}, 60_000)
