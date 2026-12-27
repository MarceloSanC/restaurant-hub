import { describe, expect, it } from 'vitest'
import type { ScheduleOperation } from '@/shared/api/schema'
import { clearDraft, readDraft, writeDraft } from './draft'

const OP: ScheduleOperation = { op: 'change_demand_quantity', demand_id: 'd1', quantity: 2 }
const KEY = 'rh:schedule-draft:ana:s1'

describe('rascunho da escala no navegador', () => {
  it('guarda e devolve o lote com a versão em que nasceu', () => {
    writeDraft('ana', 's1', { version: 3, batch: [OP], accepted: { a: 'b' } })
    expect(readDraft('ana', 's1')).toEqual({ version: 3, batch: [OP], accepted: { a: 'b' } })
  })

  it('é do usuário: a sessão de outra pessoa no mesmo navegador não vê o rascunho', () => {
    writeDraft('ana', 's1', { version: 3, batch: [OP], accepted: {} })
    expect(readDraft('bruno', 's1')).toBeNull()
    expect(readDraft('ana', 's1')).not.toBeNull()
  })

  it('lote vazio apaga o rascunho (nada pendente = nada a guardar)', () => {
    writeDraft('ana', 's1', { version: 3, batch: [OP], accepted: {} })
    writeDraft('ana', 's1', { version: 3, batch: [], accepted: {} })
    expect(window.localStorage.getItem(KEY)).toBeNull()
  })

  it('conteúdo corrompido no storage é ignorado e apagado', () => {
    window.localStorage.setItem(KEY, JSON.stringify({ version: '3', batch: 'x' }))
    expect(readDraft('ana', 's1')).toBeNull()
    expect(window.localStorage.getItem(KEY)).toBeNull()
    window.localStorage.setItem(KEY, JSON.stringify({ version: 3, batch: [{ nope: 1 }], accepted: {} }))
    expect(readDraft('ana', 's1')).toBeNull()
  })

  it('sem rascunho, ou rascunho vazio, não há nada a restaurar; clearDraft apaga', () => {
    expect(readDraft('ana', 's1')).toBeNull()
    window.localStorage.setItem(KEY, JSON.stringify({ version: 1, batch: [], accepted: {} }))
    expect(readDraft('ana', 's1')).toBeNull()
    writeDraft('ana', 's1', { version: 1, batch: [OP], accepted: {} })
    clearDraft('ana', 's1')
    expect(window.localStorage.getItem(KEY)).toBeNull()
  })
})
