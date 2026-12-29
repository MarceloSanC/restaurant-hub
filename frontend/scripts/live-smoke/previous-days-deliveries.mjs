#!/usr/bin/env node
/**
 * Roteiro LIVE das entregas e saídas de dias anteriores que ficaram abertas (issue #426): o aviso e o dia de
 * cada uma na lista de hoje, a pendente de anteontem numa saída de hoje, a saída antiga encerrada e o dia
 * passado aberto pela seta. O gerente em 375 px; o dono em 1280 px.
 *
 * ESTE GRAVA: um entregador (desativado no fim), quatro entregas inventadas e duas saídas, todas encerradas
 * no fim. Liga o módulo Delivery. A API não cria entrega no passado: o roteiro recua a data das três
 * primeiras DIRETO NO BANCO, pelo comando em `PSQL_COMMAND`. Rode num restaurante de teste e num banco local.
 *
 * Uso (variáveis: `scripts/live-smoke/README.md`):
 *   LIVE_PASSWORD=… LIVE_OWNER=dono@… LIVE_MANAGER=gerente@… \
 *   PSQL_COMMAND='cd ../backend && docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U user -d restaurant_hub' \
 *     node scripts/live-smoke/previous-days-deliveries.mjs --out <arquivo>
 *
 * Exit codes: 0 nenhuma verificação falhou · 1 alguma falhou · 2 erro de ambiente
 */
import { randomUUID } from 'node:crypto'
import { account, command, DESKTOP, expect, fatal, PHONE, smoke, step, TIMEOUT } from './harness.mjs'

const { LIVE_OWNER, LIVE_MANAGER, PSQL_COMMAND } = process.env

await smoke('previous-days-deliveries', ['LIVE_OWNER', 'LIVE_MANAGER', 'PSQL_COMMAND'], async (visit) => {
  const owner = await account(LIVE_OWNER)
  const manager = await account(LIVE_MANAGER)
  const unitId = (await manager('GET', '/me')).units[0]?.id
  if (!unitId) fatal('o gerente não tem unidade')
  const unit = `/units/${unitId}`
  const path = `/u/${unitId}/entregas`
  const { modules, version } = await owner('GET', '/module-settings')
  if (!modules.delivery) await owner('PUT', '/module-settings', { modules: { ...modules, delivery: true }, expected_version: version })
  if ((await owner('GET', `${unit}/deliveries`)).open_from_previous_days_total > 0) {
    fatal('a unidade já tem entregas abertas de dias anteriores: encerre-as antes, ou use outra')
  }

  const mark = String(Date.now() % 1_000_000)
  const courier = await owner('POST', `${unit}/couriers`, { name: `Entregador ${mark}`, phone: '(11) 90000-0003', request_id: randomUUID() })
  const deliver = (name) =>
    owner('POST', `${unit}/deliveries`, {
      customer_name: `${name} ${mark}`,
      address: 'Rua do Roteiro, 1000, bloco B, apartamento 302',
      customer_phone: null,
      amount_due: '35.00',
      note: null,
      request_id: randomUUID(),
    })
  const [pending, forgotten, stuck] = [await deliver('Ana'), await deliver('Bia'), await deliver('Caio')]
  const oldRun = await owner('POST', `${unit}/runs`, { courier_id: courier.courier_id, stops: [{ delivery_id: stuck.delivery_id, expected_version: stuck.version }] })
  // Os identificadores vêm da API, nunca de fora.
  const old = [pending, forgotten, stuck].map(({ delivery_id }) => `'${delivery_id}'`).join(', ')
  await command(
    PSQL_COMMAND,
    `UPDATE deliveries SET created_at = created_at - interval '2 days' WHERE id IN (${old});\n` +
      `UPDATE delivery_runs SET created_at = created_at - interval '2 days' WHERE id = '${oldRun.run_id}';\n`,
  )
  await deliver('Duda')

  const phone = await visit(LIVE_MANAGER, PHONE)
  const desk = await visit(LIVE_OWNER, DESKTOP)
  /** O texto do cartão da entrega, ou vazio se ela não está na lista. */
  const card = (who, name) =>
    who.page.evaluate(
      (wanted) => [...document.querySelectorAll('ul[aria-label="Entregas"] > li')].find((el) => el.innerText.includes(wanted))?.innerText.replace(/\s+/g, ' ') ?? '',
      `${name} ${mark}`,
    )

  await step('a lista de hoje avisa quantas sobraram e diz o dia de cada uma', async () => {
    for (const [who, name] of [[phone, 'anteriores-1-hoje-375'], [desk, 'anteriores-1-hoje-1280']]) {
      await who.go(path)
      await who.must(/3 entregas de dias anteriores ainda estão abertas/)
      await who.must(new RegExp(`Duda ${mark}`))
      expect(/De \d\d\/\d\d/.test(await card(who, 'Ana')), `sem o dia no cartão: ${await card(who, 'Ana')}`)
      expect(!/De \d\d\/\d\d/.test(await card(who, 'Duda')), 'a de hoje saiu com dia')
      await who.fits()
      await who.shot(name)
    }
  })
  await step('a pendente de anteontem entra numa saída de hoje', async () => {
    await phone.click('Montar saída')
    await phone.pick('#run-courier', `Entregador ${mark}`)
    const box = await phone.page.waitForFunction(
      (wanted) => [...document.querySelectorAll('[role="dialog"] li label')].find((el) => el.textContent.includes(wanted))?.querySelector('button'),
      { timeout: TIMEOUT },
      `Ana ${mark}`,
    )
    await box.click()
    await phone.fits()
    await phone.shot('anteriores-2-montar-375')
    await phone.click('Montar saída')
    // A lista de trás também diz “Saída de…”: quem prova a troca de tela é o título.
    await phone.page.waitForFunction((title) => document.querySelector('main h1')?.innerText === title, { timeout: TIMEOUT }, `Saída de Entregador ${mark}`)
    await phone.must(new RegExp(`Ana ${mark}`))
    await phone.fits()
    await phone.shot('anteriores-3-saida-375')
  })
  await step('a saída de anteontem abre, sai e, encerrada, deixa de contar', async () => {
    await desk.go(path)
    await desk.page.waitForSelector(`main a[href="${path}/saidas/${oldRun.run_id}"]`, { timeout: TIMEOUT })
    await desk.go(`${path}/saidas/${oldRun.run_id}`)
    await desk.must(new RegExp(`Caio ${mark}`))
    await owner('POST', `${unit}/runs/${oldRun.run_id}/departure`, { expected_version: oldRun.version })
    await owner('POST', `${unit}/runs/${oldRun.run_id}/stops/${stuck.delivery_id}/completion`)
    await desk.go(path)
    await desk.must(/2 entregas de dias anteriores ainda estão abertas/)
    expect((await card(desk, 'Caio')) === '', 'a entrega encerrada continua na lista de hoje')
  })
  await step('a seta leva ao dia em que elas foram criadas', async () => {
    await phone.go(path)
    await phone.must(/dias anteriores ainda/)
    await phone.click('Dia anterior')
    await phone.click('Dia anterior')
    await phone.must(new RegExp(`Bia ${mark}`))
    await phone.must(/dias anteriores ainda/, { gone: true })
    expect((await card(phone, 'Duda')) === '', 'a de hoje apareceu anteontem')
    await phone.fits()
    await phone.shot('anteriores-4-anteontem-375')
  })

  // Encerra tudo: nada disto sobra aberto para amanhã.
  const { runs } = await owner('GET', `${unit}/runs`)
  for (const run of runs.filter((each) => each.courier_id === courier.courier_id && each.status === 'planned')) {
    await owner('POST', `${unit}/runs/${run.run_id}/cancellation`, { expected_version: run.version })
  }
  const left = await owner('GET', `${unit}/deliveries`)
  for (const each of [...left.open_from_previous_days, ...left.deliveries]) {
    if (each.status === 'pending' && each.customer?.name.endsWith(mark)) {
      await owner('POST', `${unit}/deliveries/${each.delivery_id}/failure`, { reason: 'cancelled', expected_version: each.version })
    }
  }
  await owner('PUT', `${unit}/couriers/${courier.courier_id}`, { name: courier.name, phone: courier.phone, active: false, expected_version: courier.version })
})
