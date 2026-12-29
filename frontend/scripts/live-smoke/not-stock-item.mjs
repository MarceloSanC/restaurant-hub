#!/usr/bin/env node
/**
 * Roteiro LIVE do item da nota que não é estoque (issue #445), com o gerente num celular de 375 px: marcar,
 * desfazer, lançar a nota com um item de fora, o que a lista guarda e a nota seguinte do mesmo fornecedor.
 *
 * ESTE GRAVA: um insumo e duas notas de um fornecedor inventado (estornadas no fim). O XML é fictício. Rode
 * num restaurante de teste.
 *
 * Uso (variáveis: `scripts/live-smoke/README.md`):
 *   LIVE_PASSWORD=… LIVE_OWNER=dono@… LIVE_MANAGER=gerente@… node scripts/live-smoke/not-stock-item.mjs --out <arquivo>
 *
 * Exit codes: 0 nenhuma verificação falhou · 1 alguma falhou · 2 erro de ambiente
 */
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { nfeXml } from '../../src/test/nfe.ts'
import { account, DESKTOP, expect, fatal, PHONE, smoke, step } from './harness.mjs'

const { LIVE_OWNER, LIVE_MANAGER } = process.env

await smoke('not-stock-item', ['LIVE_OWNER', 'LIVE_MANAGER'], async (visit) => {
  const manager = await account(LIVE_MANAGER)
  const unitId = (await manager('GET', '/me')).units[0]?.id
  if (!unitId) fatal('o gerente não tem unidade')
  const { modules } = await manager('GET', '/module-settings')
  if (!modules.inventory) fatal('ligue o módulo Estoque')
  const unit = `/units/${unitId}`
  const invoices = `/u/${unitId}/estoque/notas`

  const mark = String(Date.now() % 100_000_000).padStart(8, '0')
  const supplierTaxId = `22${mark}0181`
  const tomato = { code: 'TOM', description: `TOMATE CX 20KG ${mark}`, unit: 'CX', quantity: '2.0000', total: '180.00' }
  const freight = { code: 'FRT', description: `FRETE E EMBALAGEM RETORNAVEL PARA ENTREGA REFRIGERADA ${mark}`, unit: 'UN', quantity: '1.0000', total: '35.00' }
  const xml = (number) => nfeXml([tomato, freight], { number, supplierTaxId, supplier: `Distribuidora Fictícia ${mark}` })
  const ingredient = await manager('POST', `${unit}/ingredients`, { name: `Tomate ${mark}`, measure: 'kg' })
  await manager('PUT', `${unit}/supplier-items`, { supplier_tax_id: supplierTaxId, item_code: 'TOM', item_unit: 'CX', ingredient_id: ingredient.ingredient_id, factor: '20' })
  const balance = async () => (await manager('GET', `${unit}/stock`)).find((item) => item.ingredient_id === ingredient.ingredient_id)?.balance

  const folder = mkdtempSync(join(tmpdir(), 'nfe-ficticia-'))
  const phone = await visit(LIVE_MANAGER, PHONE)
  const read = async (who, number) => {
    await who.go(`${invoices}/nova`)
    const file = join(folder, `nota-${number}.xml`)
    writeFileSync(file, xml(number))
    await (await who.page.waitForSelector('#invoice-file')).uploadFile(file)
    await who.must(new RegExp(`nota nº ${number}, série 1`))
  }

  await step('o item novo segura a nota, com as duas saídas à mão', async () => {
    await read(phone, 1)
    await phone.must(/Falta ligar \(1\)/)
    await phone.must(/Falta ligar 1 item/)
    await phone.fits()
    await phone.shot('fora-1-falta-ligar-375')
  })
  await step('marcar tira o item da frente, e desfazer o devolve', async () => {
    await phone.click(`Não é estoque: ${freight.description}`)
    await phone.must(/Não é estoque \(1\)/)
    await phone.click(`Desfazer: ${freight.description} é estoque`)
    await phone.must(/Falta ligar \(1\)/)
    await phone.click(`Não é estoque: ${freight.description}`)
    await phone.must(/Não é estoque \(1\)/)
    await phone.must(/Falta ligar/, { gone: true })
    await phone.fits()
    await phone.shot('fora-2-marcado-375')
  })
  await step('a nota entra só com o que é estoque, e a lista guarda o que ficou de fora', async () => {
    await phone.click('Lançar no estoque')
    await phone.must(/1 item não é estoque/)
    await phone.page.evaluate(() => document.querySelector('main details summary').click())
    await phone.must(new RegExp(`${freight.description} \\(1 UN`))
    await phone.fits()
    await phone.shot('fora-3-lista-375')
    expect((await balance()) === '40.000', `o saldo ficou ${await balance()}`)
  })
  await step('a nota seguinte do mesmo fornecedor já vem com o item de fora', async () => {
    const owner = await visit(LIVE_OWNER, DESKTOP)
    await read(owner, 2)
    await owner.must(/Prontos \(1\)/)
    await owner.must(/Não é estoque \(1\)/)
    await owner.fits()
    await owner.shot('fora-4-seguinte-1280')
    await owner.click('Lançar no estoque')
    await owner.must(/Nota nº 2 lançada: 1 item entrou no estoque/)
  })
  await step('estornar devolve o saldo', async () => {
    for (const number of [1, 2]) {
      await phone.go(invoices)
      await phone.click(`Estornar nota nº ${number} de Distribuidora Fictícia ${mark}`)
      await phone.click('Estornar nota')
      await phone.must(new RegExp(`Nota nº ${number} estornada`))
    }
    expect(Number(await balance()) === 0, `o saldo ficou ${await balance()}`)
  })
  rmSync(folder, { recursive: true, force: true })
})
