#!/usr/bin/env node
/**
 * Roteiro LIVE dos pedidos para o caixa (issues #444 e #453): a unidade que não envia, o pedido que nenhum
 * item tem código, o que foi pela metade, o que esperava e alguém parou para digitar, e o cancelado depois
 * de enviado. A funcionária cuida deles num celular de 375 px; o dono, em 1280 px.
 *
 * ESTE GRAVA: as chaves do Eyemobile, a loja da unidade, dois produtos, uma mesa (desativada no fim) e cinco
 * pedidos. Liga "Pedidos em mesa". Rode num restaurante de teste, com o backend apontando para o Eyemobile
 * FALSO (`EYEMOBILE_BASE_URL`; o servidor é o de `backend/tests/fakes/features/pos/eyemobile_order_server.py`,
 * com a loja de `open_state` também em `shops`) e com `POS_ORDER_SENDING_ENABLED=true`.
 *
 * Quem envia é um comando do backend, que o roteiro chama em `TILL_SEND_COMMAND`; na pasta `backend/`, com o
 * mesmo ambiente da API: `python -m restaurant_hub.cli send-table-orders`.
 *
 * Uso (variáveis: `scripts/live-smoke/README.md`):
 *   LIVE_PASSWORD=… LIVE_OWNER=dono@… LIVE_EMPLOYEE=func@… POS_ACCESS_KEY=… POS_SECRET_KEY=… \
 *   TILL_SEND_COMMAND='cd ../backend && uv run python -m restaurant_hub.cli send-table-orders' \
 *     node scripts/live-smoke/till-orders.mjs --out <arquivo>
 *
 * Exit codes: 0 nenhuma verificação falhou · 1 alguma falhou · 2 erro de ambiente
 */
import { randomUUID } from 'node:crypto'
import { account, command, DESKTOP, expect, fatal, PHONE, smoke, step } from './harness.mjs'

const { LIVE_OWNER, LIVE_EMPLOYEE, POS_ACCESS_KEY, POS_SECRET_KEY, TILL_SEND_COMMAND } = process.env

await smoke('till-orders', ['LIVE_OWNER', 'LIVE_EMPLOYEE', 'POS_ACCESS_KEY', 'POS_SECRET_KEY', 'TILL_SEND_COMMAND'], async (visit) => {
  const owner = await account(LIVE_OWNER)
  const employee = await account(LIVE_EMPLOYEE)
  const unitId = (await employee('GET', '/me')).units[0]?.id
  if (!unitId) fatal('a funcionária não tem unidade')
  const unit = `/units/${unitId}`
  const path = `/u/${unitId}/mesas/caixa`

  const { modules, version } = await owner('GET', '/module-settings')
  if (!modules.ordering) await owner('PUT', '/module-settings', { modules: { ...modules, ordering: true }, expected_version: version })

  // Pedido que sobrou de outra rodada sai da frente.
  const list = () => owner('GET', `${unit}/till-orders`)
  if ((await list()).some((order) => order.task !== null)) fatal('a unidade já tem pedidos para o caixa: resolva-os antes, ou use outra')

  const mark = String(Date.now() % 1_000_000)
  const product = async (name, code, price) => {
    const { id } = await owner('POST', '/products', { name: `${name} ${mark}`, group: 'Roteiro', pos_code: code })
    await owner('PUT', `/menu/items/${id}`, { price, description: null, position: 0, on_menu: true, expected_version: 0 })
    return { product_id: id, quantity: 1, note: null }
  }
  const coded = await product('Moqueca', `7${mark}`, '89.90')
  const uncoded = await product('Costelinha ao molho de goiabada com arroz de carreteiro', null, '1234.50')
  const tableName = `Varanda ${mark}`
  const table = await owner('POST', `${unit}/tables`, { name: tableName })
  const service = await owner('POST', `${unit}/tables/${table.table_id}/services`)
  const order = (items) => owner('POST', `${unit}/table-services/${service.service_id}/orders`, { items, request_id: randomUUID() })
  const send = () => command(TILL_SEND_COMMAND)

  if ((await owner('GET', `${unit}/till-sending`)).sends_orders) await owner('DELETE', `${unit}/pos-shop`)
  const waiter = await visit(LIVE_EMPLOYEE, PHONE)
  const boss = await visit(LIVE_OWNER, DESKTOP)

  await step('unidade que não envia: a lista vazia manda digitar cada pedido no caixa', async () => {
    await waiter.go(path)
    await waiter.must(/Os pedidos não vão sozinhos para o caixa/)
    await waiter.fits()
    await waiter.shot('caixa-1-nao-envia-375')
  })

  await owner('PUT', '/pos/connection/credentials', { access_key: POS_ACCESS_KEY, secret_key: POS_SECRET_KEY })
  const shop = (await owner('GET', '/pos/shops')).shops.find(({ active }) => active)
  await owner('PUT', `${unit}/pos-shop`, { shop_id: shop.shop_id })

  await step('unidade que envia e nada pendente: a lista vazia diz que não há o que fazer', async () => {
    await waiter.go(path)
    await waiter.must(/Nada para fazer no caixa/)
  })

  await order([uncoded, coded])
  await order([uncoded])
  await send()
  await step('o pedido sem código aparece inteiro para digitar, e o que foi pela metade só com o que faltou', async () => {
    await waiter.go(path)
    await waiter.must(/Para fazer no caixa \(2\)/)
    await waiter.must(/Digitar o que faltou/)
    await waiter.must(/Já no caixa, não digite: 1× Moqueca/)
    await waiter.must(/Nenhum item deste pedido tem código do caixa/)
    await waiter.fits()
    await waiter.shot('caixa-2-digitar-375')
    await boss.go(path)
    await boss.must(/Para fazer no caixa \(2\)/)
    await boss.fits()
    await boss.shot('caixa-2-digitar-1280')
  })
  await step('marcar como digitado pede confirmação e tira o pedido da lista, também na tela do dono', async () => {
    for (const left of [1, 0]) {
      const name = await waiter.page.$$eval('main li button', (all) => all.map((el) => el.getAttribute('aria-label')).find((label) => label?.startsWith('Marcar como digitado')))
      await waiter.click(name)
      await waiter.must(/já está digitado no caixa\?|já estão digitados no caixa\?/)
      await waiter.fits()
      await waiter.click('Cancelar')
      await waiter.focusReturns(name)
      await waiter.click(name)
      await waiter.click('Marcar como digitado')
      await waiter.must(left > 0 ? /Para fazer no caixa \(1\)/ : /Nada para fazer no caixa/)
    }
    await boss.must(/Nada para fazer no caixa/)
  })

  // Sem a loja, o envio que já existe não sai e espera a próxima tentativa.
  await order([coded])
  await owner('DELETE', `${unit}/pos-shop`)
  await send()
  await step('o que espera o envio não mostra código nem preço; parar o envio libera a digitação', async () => {
    await waiter.go(path)
    await waiter.must(/Ainda no envio \(1\)/)
    await waiter.must(/Não digite ainda/)
    expect(!(await waiter.text()).includes(`7${mark}`), 'o código do caixa apareceu antes de parar o envio')
    await waiter.fits()
    await waiter.shot('caixa-3-esperando-375')
    const name = await waiter.page.$eval('main li button[aria-label^="Parar o envio"]', (el) => el.getAttribute('aria-label'))
    await waiter.click(name)
    await waiter.must(/Você parou o envio: este pedido não vai mais sozinho/)
    await waiter.must(new RegExp(`Código 7${mark}`))
    const card = await waiter.page.evaluate(() => document.activeElement?.tagName)
    expect(card === 'LI', `o foco não acompanhou o pedido: está em ${card}`)
    await waiter.shot('caixa-4-parado-375')
    await boss.must(/Pergunte quem ficou com ele antes de digitar/)
    await waiter.click(name.replace('Parar o envio para digitar', 'Marcar como digitado'))
    await waiter.click('Marcar como digitado')
    await waiter.must(/para fazer no caixa \(\d\)|Os pedidos não vão sozinhos/i)
    expect((await list()).length === 0, 'o pedido continua na lista do servidor')
  })

  await owner('PUT', `${unit}/pos-shop`, { shop_id: shop.shop_id })
  const sent = await order([coded])
  await send()
  await owner('PATCH', `${unit}/orders/${sent.order_id}`, { status: 'cancelled', expected_version: sent.version })
  await step('cancelado depois de enviado: a lista pede o cancelamento no caixa', async () => {
    await boss.go(path)
    await boss.must(/Cancelar no caixa/)
    await boss.must(/o cancelamento não vai sozinho/)
    await boss.shot('caixa-5-cancelar-1280')
    const name = await boss.page.$eval('main li button[aria-label^="Marcar como cancelado"]', (el) => el.getAttribute('aria-label'))
    await boss.click(name)
    await boss.click('Marcar como cancelado no caixa')
    await boss.must(/Nada para fazer no caixa/)
  })

  // Devolve o salão como estava: sem pedido em aberto e com a mesa fora de uso.
  const { orders } = await owner('GET', `${unit}/table-services/${service.service_id}`)
  for (const { order_id, status, version: current } of orders) {
    if (status !== 'cancelled' && status !== 'delivered') await owner('PATCH', `${unit}/orders/${order_id}`, { status: 'cancelled', expected_version: current })
  }
  for (const { order_id, version: current, task } of (await list()).filter((left) => left.task !== null)) await owner('POST', `${unit}/till-orders/${order_id}/settle`, { task, expected_version: current })
  await owner('POST', `${unit}/table-services/${service.service_id}/close`)
  await owner('PATCH', `${unit}/tables/${table.table_id}`, { active: false })
})
