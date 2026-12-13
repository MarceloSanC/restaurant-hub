import { describe, expect, it } from 'vitest'
import type { ScheduleOperation } from '@/shared/api/schema'
import { clearDraft, readDraft, writeDraft } from './draft'

const OP: ScheduleOperation = { op: 'change_demand_quantity', demand_id: 'd1', quantity: 2 }
const KEY = 'rh:schedule-draft:s1'

describe('rascunho da escala no navegador', () => {
  it('guarda e devolve o lote da mesma versão', () => {
    writeDraft('s1', { version: 3, batch: [OP], accepted: { a: 'b' } })
    expect(readDraft('s1', 3)).toEqual({ version: 3, batch: [OP], accepted: { a: 'b' } })
  })

  it('lote vazio apaga o rascunho (nada pendente = nada a guardar)', () => {
    writeDraft('s1', { version: 3, batch: [OP], accepted: {} })
    writeDraft('s1', { version: 3, batch: [], accepted: {} })
    expect(window.localStorage.getItem(KEY)).toBeNull()
  })

  it('rascunho de outra versão (alguém publicou) é descartado ao abrir', () => {
    writeDraft('s1', { version: 3, batch: [OP], accepted: {} })
    expect(readDraft('s1', 4)).toBeNull()
    expect(window.localStorage.getItem(KEY)).toBeNull()
  })

  it('conteúdo corrompido no storage é ignorado e apagado', () => {
    window.localStorage.setItem(KEY, JSON.stringify({ version: '3', batch: 'x' }))
    expect(readDraft('s1', 3)).toBeNull()
    expect(window.localStorage.getItem(KEY)).toBeNull()
    window.localStorage.setItem(KEY, JSON.stringify({ version: 3, batch: [{ nope: 1 }], accepted: {} }))
    expect(readDraft('s1', 3)).toBeNull()
  })

  it('sem rascunho, ou rascunho vazio, não há nada a restaurar; clearDraft apaga', () => {
    expect(readDraft('s1', 1)).toBeNull()
    window.localStorage.setItem(KEY, JSON.stringify({ version: 1, batch: [], accepted: {} }))
    expect(readDraft('s1', 1)).toBeNull()
    writeDraft('s1', { version: 1, batch: [OP], accepted: {} })
    clearDraft('s1')
    expect(window.localStorage.getItem(KEY)).toBeNull()
  })
})
