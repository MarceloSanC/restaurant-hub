import { describe, expect, it } from 'vitest'
import type { ModuleId } from '@/shared/api/planned'
import { ROLES, type Role } from '@/shared/api/schema'
import { MODULES, type ModulePreferences } from '@/entities/modules'
import { buildNavigation, type NavSection } from './navigation'

const ALL_ON = Object.fromEntries(MODULES.map((m) => [m.id, true])) as ModulePreferences
const without = (...ids: ModuleId[]): ModulePreferences => ({ ...ALL_ON, ...Object.fromEntries(ids.map((id) => [id, false])) })

const UNIT = 'u1'
const nav = (role: Role | null, options: { unitId?: string | null; unitName?: string | null; modules?: ModulePreferences } = {}) =>
  buildNavigation({
    role,
    unitId: options.unitId === undefined ? UNIT : options.unitId,
    unitName: options.unitName === undefined ? 'Centro' : options.unitName,
    modules: options.modules ?? ALL_ON,
  })

const labels = (sections: NavSection[]) => sections.map((s) => [s.title ?? null, s.items.map((i) => i.label)] as const)
const links = (sections: NavSection[]) => sections.flatMap((s) => s.items.map((i) => i.to))
const section = (sections: NavSection[], title: string) => sections.find((s) => s.title === title)

describe('buildNavigation — por papel (todos os módulos ligados, com unidade em foco)', () => {
  it('dono: unidade (equipe, escala, ponto, estoque, vendas, mesas, cozinha, cardápio, entregas), restaurante (minha escala, funções, produtos, hub) e configurações', () => {
    expect(labels(nav('owner'))).toEqual([
      [null, ['Início']],
      ['Centro', ['Equipe', 'Escala', 'Ponto', 'Estoque', 'Vendas', 'Mesas', 'Cozinha', 'Cardápio', 'Entregas']],
      ['Restaurante', ['Minha escala', 'Funções', 'Produtos', 'Hub de análise']],
      [null, ['Configurações']],
    ])
  })

  it('gerente: igual ao dono na navegação (a diferença está dentro de Configurações)', () => {
    expect(labels(nav('manager'))).toEqual(labels(nav('owner')))
  })

  it('RH: equipe, escala (leitura), ponto, mesas, cozinha e cardápio; sem estoque, vendas, entregas, produtos e hub', () => {
    expect(labels(nav('hr'))).toEqual([
      [null, ['Início']],
      ['Centro', ['Equipe', 'Escala', 'Ponto', 'Mesas', 'Cozinha', 'Cardápio']],
      ['Restaurante', ['Minha escala', 'Funções']],
      [null, ['Configurações']],
    ])
  })

  it('funcionário: mesas, cozinha e cardápio da unidade, e a própria escala', () => {
    expect(labels(nav('employee'))).toEqual([
      [null, ['Início']],
      ['Centro', ['Mesas', 'Cozinha', 'Cardápio']],
      ['Restaurante', ['Minha escala']],
      [null, ['Configurações']],
    ])
  })

  it('admin da plataforma: escolher empresa e restaurantes — nada de tenant', () => {
    expect(labels(nav('platform_admin', { unitId: null, unitName: null }))).toEqual([
      [null, ['Escolher empresa']],
      ['Plataforma', ['Restaurantes', 'Assinaturas']],
      [null, ['Configurações']],
    ])
    expect(labels(nav('platform_admin'))).toEqual(labels(nav('platform_admin', { unitId: null })))
  })

  it('dono em sessão de acesso do admin: sem "minha escala" (o sujeito é o admin, sem cadastro)', () => {
    const items = (impersonating: boolean) =>
      buildNavigation({ role: 'owner', unitId: 'u1', unitName: 'Centro', modules: ALL_ON, impersonating })
        .flatMap((section) => section.items)
        .map((item) => item.label)
    expect(items(false)).toContain('Minha escala')
    expect(items(true)).not.toContain('Minha escala')
    expect(items(true)).toEqual(items(false).filter((label) => label !== 'Minha escala'))
  })

  it('sem papel (sessão ainda não resolvida): só início e configurações', () => {
    expect(labels(nav(null))).toEqual([
      [null, ['Início']],
      [null, ['Configurações']],
    ])
  })

  it('todo papel tem o início (`/`) primeiro e "Configurações" por último', () => {
    for (const role of ROLES) {
      const sections = nav(role)
      const label = role === 'platform_admin' ? 'Escolher empresa' : 'Início'
      expect(sections[0]?.items[0]).toMatchObject({ to: '/', label, end: true })
      expect(sections[sections.length - 1]?.items).toEqual([expect.objectContaining({ to: '/configuracoes', label: 'Configurações' })])
    }
  })
})

describe('buildNavigation — unidade em foco', () => {
  it('os links da unidade levam o id da unidade no path', () => {
    expect(section(nav('owner', { unitId: 'abc' }), 'Centro')?.items.map((i) => i.to)).toEqual([
      '/u/abc/equipe',
      '/u/abc/escala',
      '/u/abc/ponto',
      '/u/abc/estoque',
      '/u/abc/vendas',
      '/u/abc/mesas',
      '/u/abc/cozinha',
      '/u/abc/cardapio',
      '/u/abc/entregas',
    ])
  })

  it('sem unidade em foco, a seção de unidade some (nada de link para /u/null)', () => {
    for (const role of ['owner', 'manager', 'hr'] as const) {
      const sections = nav(role, { unitId: null, unitName: null })
      expect(links(sections).some((to) => to.startsWith('/u/'))).toBe(false)
      expect(section(sections, 'Restaurante')).toBeDefined()
    }
  })

  it('unidade do path que o ator não enxerga (sem nome): a seção aparece com o título genérico', () => {
    expect(nav('manager', { unitId: 'x', unitName: null })[1]?.title).toBe('Unidade')
  })

  it('o título da seção é o nome da unidade', () => {
    expect(nav('owner', { unitName: 'Shopping Norte' })[1]?.title).toBe('Shopping Norte')
  })
})

describe('buildNavigation — módulos do restaurante', () => {
  it('ponto desligado: some o item da unidade', () => {
    const sections = nav('owner', { modules: without('timeclock') })
    expect(section(sections, 'Centro')?.items.map((i) => i.label)).toEqual(['Equipe', 'Escala', 'Estoque', 'Vendas', 'Mesas', 'Cozinha', 'Cardápio', 'Entregas'])
  })

  it('hub desligado: some do restaurante', () => {
    expect(section(nav('owner', { modules: without('hub') }), 'Restaurante')?.items.map((i) => i.label)).toEqual([
      'Minha escala',
      'Funções',
      'Produtos',
    ])
  })

  it('estoque desligado: some Estoque da unidade; Produtos fica enquanto o cardápio o usa, e nada volta em "Em breve"', () => {
    for (const role of ['owner', 'manager'] as const) {
      const all = nav(role).flatMap((s) => s.items.map((i) => i.label))
      const items = (modules: ModulePreferences) => nav(role, { modules }).flatMap((s) => s.items.map((i) => i.label))
      expect(items(without('inventory'))).toEqual(all.filter((label) => label !== 'Estoque'))
      expect(items({ ...without('inventory'), 'table-orders': false })).not.toContain('Produtos')
    }
  })

  it('pedidos em mesa desligado: somem Mesas, Cozinha e Cardápio de todo papel; o funcionário fica sem seção de unidade', () => {
    for (const role of ['owner', 'manager', 'hr', 'employee'] as const) {
      const sections = nav(role, { modules: without('table-orders') })
      const items = sections.flatMap((s) => s.items.map((i) => i.label))
      expect(items).toEqual(nav(role).flatMap((s) => s.items.map((i) => i.label)).filter((label) => !['Mesas', 'Cozinha', 'Cardápio'].includes(label)))
      if (role === 'employee') expect(section(sections, 'Centro')).toBeUndefined()
    }
  })

  it('vendas desligadas: some só Vendas da unidade, e nada volta em "Em breve"', () => {
    for (const role of ['owner', 'manager'] as const) {
      const items = nav(role, { modules: without('pos') }).flatMap((s) => s.items.map((i) => i.label))
      expect(items).toEqual(nav(role).flatMap((s) => s.items.map((i) => i.label)).filter((label) => label !== 'Vendas'))
    }
  })

  it('escala desligada (defensivo — o módulo é obrigatório): somem escala e minha escala; equipe e funções ficam', () => {
    const sections = nav('manager', { modules: without('scheduling') })
    expect(section(sections, 'Centro')?.items.map((i) => i.label)).toEqual(['Equipe', 'Ponto', 'Estoque', 'Vendas', 'Mesas', 'Cozinha', 'Cardápio', 'Entregas'])
    expect(section(sections, 'Restaurante')?.items.map((i) => i.label)).toEqual(['Funções', 'Produtos', 'Hub de análise'])
  })

  it('funcionário com a escala desligada fica sem a seção Restaurante (seção vazia não aparece)', () => {
    expect(labels(nav('employee', { modules: without('scheduling') }))).toEqual([
      [null, ['Início']],
      ['Centro', ['Mesas', 'Cozinha', 'Cardápio']],
      [null, ['Configurações']],
    ])
  })

  it('entregas desligadas: some só Entregas da unidade', () => {
    for (const role of ['owner', 'manager'] as const) {
      const items = nav(role, { modules: without('delivery') }).flatMap((s) => s.items.map((i) => i.label))
      expect(items).toEqual(nav(role).flatMap((s) => s.items.map((i) => i.label)).filter((label) => label !== 'Entregas'))
    }
  })

  it('sem módulo planejado, "Em breve" não aparece', () => {
    expect(MODULES.filter((m) => m.availability === 'planned')).toEqual([])
    for (const role of ROLES) expect(section(nav(role), 'Em breve')).toBeUndefined()
  })

  it('preferência ausente para um módulo conta como ligado (módulo novo aparece)', () => {
    const partial = { hub: true } as ModulePreferences
    expect(labels(nav('owner', { modules: partial }))).toEqual(labels(nav('owner')))
  })
})

describe('buildNavigation — integridade', () => {
  it('itens de recurso previsto levam o selo "Prévia"; os reais, não', () => {
    const items = nav('owner').flatMap((s) => s.items)
    const badge = (label: string) => items.find((i) => i.label === label)?.badge
    for (const label of ['Ponto', 'Hub de análise']) expect(badge(label), label).toBe('Prévia')
    // Escala real desde a Stage 4.5 do backend: sem selo.
    for (const label of ['Escala', 'Minha escala']) expect(badge(label), label).toBeUndefined()
    for (const label of ['Início', 'Equipe', 'Estoque', 'Vendas', 'Mesas', 'Cozinha', 'Cardápio', 'Entregas', 'Funções', 'Produtos', 'Configurações']) expect(badge(label), label).toBeUndefined()
  })

  it('nenhum destino repetido e todo item tem ícone', () => {
    for (const role of ROLES) {
      const items = nav(role).flatMap((s) => s.items)
      expect(new Set(items.map((i) => i.to)).size, role).toBe(items.length)
      for (const item of items) expect(item.icon, `${role}/${item.label}`).toBeTruthy()
    }
  })
})
