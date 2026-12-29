#!/usr/bin/env node
/**
 * Roteiro LIVE do nome da pessoa nas telas (issues #437, #450 e #456): o dono escreve um nome comprido em Minha
 * conta, lança em cada módulo, e o gerente e a funcionária leem quem lançou, inteiro, em 375 px.
 *
 * ESTE GRAVA: um insumo, uma nota inventada (estornada no fim), um produto, uma mesa (desativada no fim) com um
 * pedido (cancelado), uma pessoa na equipe (desligada no fim) e a baixa de hoje; **substitui a venda de hoje** da
 * unidade do gerente. Liga "Pedidos em mesa" e devolve o módulo e o nome do dono como estavam. Rode num
 * restaurante de teste, com uma função de trabalho na unidade.
 *
 * Uso (variáveis: `scripts/live-smoke/README.md`):
 *   LIVE_PASSWORD=… LIVE_OWNER=dono@… LIVE_MANAGER=gerente@… LIVE_EMPLOYEE=func@… \
 *     node scripts/live-smoke/names-on-screens.mjs --out <arquivo>
 *
 * Exit codes: 0 nenhuma verificação falhou · 1 alguma falhou · 2 erro de ambiente
 */
import { randomUUID } from 'node:crypto'
import { nfeXml } from '../../src/test/nfe.ts'
import { account, DESKTOP, expect, fatal, PHONE, smoke, step } from './harness.mjs'

const { LIVE_OWNER, LIVE_MANAGER, LIVE_EMPLOYEE } = process.env

await smoke('names-on-screens', ['LIVE_OWNER', 'LIVE_MANAGER', 'LIVE_EMPLOYEE'], async (visit) => {
  const owner = await account(LIVE_OWNER)
  const manager = await account(LIVE_MANAGER)
  const employee = await account(LIVE_EMPLOYEE)
  const mine = (await manager('GET', '/me')).units[0]
  if (!mine) fatal('o gerente não tem unidade')
  if (!(await employee('GET', '/me')).units.some(({ id }) => id === mine.id)) fatal('a funcionária precisa ser da unidade do gerente')
  const me = await owner('GET', '/me')
  const unit = `/units/${mine.id}`
  const screen = `/u/${mine.id}`
  const setOrdering = async (ordering) => {
    const { modules, version } = await owner('GET', '/module-settings')
    if (modules.ordering !== ordering) await owner('PUT', '/module-settings', { modules: { ...modules, ordering }, expected_version: version })
    return modules.ordering
  }
  const had = await setOrdering(true)

  const mark = String(Date.now() % 100_000_000).padStart(8, '0')
  const name = `Maria Aparecida dos Santos Vasconcelos de Albuquerque ${mark}`
  const phone = await visit(LIVE_OWNER, PHONE)
  await step('o dono escreve o próprio nome em Minha conta', async () => {
    await phone.go('/configuracoes/conta')
    await phone.fill('#account-name', name)
    await phone.click('Salvar nome')
    await phone.must(/Nome salvo/)
    await phone.fits()
    await phone.shot('nome-1-conta-375')
    expect((await owner('GET', '/me')).name === name, 'o servidor não gravou o nome')
  })

  // O dono lança em cada módulo.
  const day = new Intl.DateTimeFormat('en-CA', { timeZone: mine.timezone }).format(new Date())
  const ingredient = await owner('POST', `${unit}/ingredients`, { name: `Farinha de trigo especial para massa fresca ${mark}`, measure: 'kg' })
  await owner('POST', `${unit}/stock/${ingredient.ingredient_id}/receipts`, { quantity: '10' })
  const supplierTaxId = `33${mark}0181`
  await owner('PUT', `${unit}/supplier-items`, { supplier_tax_id: supplierTaxId, item_code: 'TOM-01', item_unit: 'CX', ingredient_id: ingredient.ingredient_id, factor: '20' })
  const invoice = await owner('POST', `${unit}/invoices`, nfeXml([{}], { supplierTaxId, supplier: `Fornecedor Fictício ${mark}` }))
  const product = await owner('POST', '/products', { name: `Talharim ao molho de tomate assado ${mark}`, group: 'Roteiro', pos_code: `N${mark}` })
  await owner('PUT', `/products/${product.id}/recipe`, { expected_version: 0, items: [{ ingredient_id: ingredient.ingredient_id, quantity: '0.25' }] })
  await owner('PUT', `/menu/items/${product.id}`, { price: '30.00', description: null, position: 0, on_menu: true, expected_version: 0 })
  await owner('POST', `${unit}/sales/imports`, `dia;codigo;nome;quantidade;valor_total\n${day.split('-').reverse().join('/')};N${mark};Talharim;4;120,00`)
  await owner('PUT', `${unit}/sales-depletions/${day}`)
  const table = await owner('POST', `${unit}/tables`, { name: `Roteiro ${mark}` })
  const service = await owner('POST', `${unit}/tables/${table.table_id}/services`)
  const order = await owner('POST', `${unit}/table-services/${service.service_id}/orders`, { items: [{ product_id: product.id, quantity: 1, note: null }], request_id: randomUUID() })
  const role = (await owner('GET', '/job-functions')).find(({ all_units, unit_ids }) => all_units || unit_ids.includes(mine.id))
  if (!role) fatal('a unidade não tem função de trabalho')
  const cook = { name: `Raimundo Nonato de Albuquerque Cavalcanti ${mark}`, workload_profile: { type: 'on_demand' }, job_function_ids: [role.id] }
  const { id: cookId } = await owner('POST', `${unit}/employees`, cook)

  const team = await visit(LIVE_MANAGER, PHONE)
  const reads = (who, check, path, shot) =>
    step(check, async () => {
      await who.go(path)
      await who.must(new RegExp(name))
      await who.whole(name)
      await who.fits()
      await who.shot(shot)
    })
  await reads(team, 'gerente: histórico do estoque', `${screen}/estoque?insumo=${ingredient.ingredient_id}`, 'nome-2-historico-375')
  await reads(team, 'gerente: notas de compra', `${screen}/estoque/notas`, 'nome-3-notas-375')
  await reads(team, 'gerente: baixa do dia', `${screen}/estoque/baixa?dia=${day}`, 'nome-4-baixa-375')
  await reads(team, 'gerente: vendas do dia', `${screen}/vendas?dia=${day}`, 'nome-5-vendas-375')
  await reads(phone, 'dono: lista de usuários, com o e-mail junto', '/configuracoes/usuarios', 'nome-6-usuarios-375')
  await step('gerente: o e-mail do dono não aparece no lugar do nome', async () => {
    await team.go(`${screen}/estoque/notas`)
    await team.must(new RegExp(name))
    expect(!(await team.text()).includes(LIVE_OWNER), 'o e-mail do dono está na tela')
  })
  await step('gerente: nome comprido de insumo, de produto e de quem trabalha aparece inteiro', async () => {
    await team.go(`${screen}/estoque?q=${mark}`)
    await team.must(new RegExp(ingredient.name))
    await team.whole(ingredient.name)
    await team.go(`/produtos?q=${mark}`)
    await team.must(new RegExp(product.name))
    await team.whole(product.name)
    await team.fits()
    await team.shot('nome-7-produtos-375')
    await team.go(`${screen}/equipe`)
    await team.must(new RegExp(cook.name))
    await team.whole(cook.name)
  })
  const waiter = await visit(LIVE_EMPLOYEE, PHONE)
  await reads(waiter, 'funcionária: quem lançou o pedido, no atendimento', `${screen}/mesas/atendimento/${service.service_id}`, 'nome-8-atendimento-375')
  await reads(waiter, 'funcionária: quem lançou o pedido, na cozinha', `${screen}/cozinha`, 'nome-9-cozinha-375')

  const desk = await visit(LIVE_OWNER, DESKTOP)
  await step('dono: em 1280 px, a lista de usuários mostra o nome e cada botão fica à vista', async () => {
    await desk.go('/configuracoes/usuarios')
    await desk.must(new RegExp(name))
    await desk.fits()
    await desk.shot('nome-10-usuarios-1280')
  })
  await step('dono: em 1280 px, os limites das regras da escala ficam à vista', async () => {
    await desk.go('/configuracoes/escala')
    await desk.must(/Teto semanal/)
    const hidden = await desk.page.$$eval('main table', (tables) => tables.map((table) => table.scrollWidth - table.parentElement.clientWidth).filter((over) => over > 0))
    expect(hidden.length === 0, `a tabela passa ${hidden[0]} px do cartão`)
  })

  await owner('PATCH', `${unit}/orders/${order.order_id}`, { status: 'cancelled', expected_version: order.version })
  await owner('POST', `${unit}/table-services/${service.service_id}/close`)
  await owner('PATCH', `${unit}/tables/${table.table_id}`, { active: false })
  await owner('POST', `${unit}/invoices/${invoice.invoice_id}/reversals`, {})
  await owner('POST', `${unit}/employees/${cookId}/termination`)
  await owner('PUT', '/me/name', { name: me.name })
  await setOrdering(had)
})
