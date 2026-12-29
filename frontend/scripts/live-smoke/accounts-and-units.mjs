#!/usr/bin/env node
/**
 * Roteiro LIVE do que se corrige em conta e em unidade (issue #451): a administração corrige o e-mail de um dono
 * que ainda não definiu a senha, quem pode criar a conta gera um novo link para entregar em mãos, e o dono
 * renomeia a unidade. Em 375 px; a lista de usuários também em 1280 px.
 *
 * ESTE GRAVA: um segundo dono convidado, que fica pendente, e uma conta de gerente, desativada no fim. O nome da
 * unidade volta ao que era. Os endereços são inventados, em `.invalid`. Rode num restaurante de teste.
 *
 * Uso (variáveis: `scripts/live-smoke/README.md`):
 *   LIVE_PASSWORD=… LIVE_ADMIN=admin@… LIVE_OWNER=dono@… LIVE_HR=rh@… node scripts/live-smoke/accounts-and-units.mjs --out <arquivo>
 *
 * Exit codes: 0 nenhuma verificação falhou · 1 alguma falhou · 2 erro de ambiente
 */
import { account, DESKTOP, expect, fatal, PHONE, smoke, step, TIMEOUT } from './harness.mjs'

const { LIVE_PASSWORD, LIVE_ADMIN, LIVE_OWNER, LIVE_HR } = process.env

await smoke('accounts-and-units', ['LIVE_ADMIN', 'LIVE_OWNER', 'LIVE_HR'], async (visit) => {
  const admin = await account(LIVE_ADMIN)
  const owner = await account(LIVE_OWNER)
  const hr = await account(LIVE_HR)
  const { units, restaurant: { id: restaurantId } } = await owner('GET', '/me')
  const theirs = (await hr('GET', '/me')).units[0]
  const unit = units.find(({ id }) => id === theirs?.id)
  if (!unit) fatal('o RH não tem unidade')
  const restaurant = (await admin('GET', '/platform/restaurants')).find((each) => each.id === restaurantId)
  const mark = String(Date.now() % 100_000_000)

  // ── e-mail do dono ──
  const wrong = `dona.com.endereco.errado-${mark}@restaurante.invalid`
  const right = `dona.com.endereco.certo-${mark}@restaurante.invalid`
  await admin('POST', `/restaurants/${restaurantId}/owners`, { email: wrong })
  const platform = await visit(LIVE_ADMIN, PHONE)
  await step('administração: o dono pendente e as ações dele cabem no celular', async () => {
    await platform.go('/plataforma/restaurantes')
    await platform.must(new RegExp(wrong))
    await platform.fits()
    await platform.shot('conta-1-restaurantes-375')
  })
  await step('administração: corrigir o e-mail reenvia o convite e tira o endereço errado da lista', async () => {
    const open = `Corrigir e-mail de ${wrong}`
    await platform.click(open)
    await platform.must(new RegExp(`O convite de ${restaurant.name} foi para`))
    await platform.fits()
    await platform.shot('conta-2-corrigir-375')
    await platform.click('Cancelar')
    await platform.focusReturns(open)
    await platform.click(open)
    await platform.fill('[role="dialog"] input[type="email"]', LIVE_OWNER)
    await platform.click('Corrigir e reenviar convite')
    await platform.must(/e-mail já registrado/i)
    await platform.fill('[role="dialog"] input[type="email"]', right)
    await platform.click('Corrigir e reenviar convite')
    await platform.must(new RegExp(`Novo convite enviado para ${right}`))
    await platform.must(new RegExp(wrong), { gone: true })
  })

  // ── novo link em mãos ──
  const email = `gerente.convidada-${mark}@restaurante.invalid`
  const person = 'Gerente Convidada pelo Roteiro'
  await owner('POST', '/users/invitations', { email, role: 'manager', unit_ids: [unit.id], name: person })
  const stranger = await visit(null, PHONE)
  const issue = async (who, shot) => {
    const open = `Gerar novo link para ${email}`
    await who.go('/configuracoes/usuarios')
    await who.must(new RegExp(email))
    await who.fits()
    await who.shot(`${shot}-lista`)
    await who.click(open)
    await who.must(/O convite ou o link que ela já tinha para de valer/)
    await who.click('Cancelar')
    await who.focusReturns(open)
    await who.click(open)
    await who.click('Gerar novo link')
    await who.must(/Link de acesso gerado/)
    await who.must(new RegExp(person))
    await who.fits()
    await who.shot(`${shot}-link`)
    const link = await who.page.$eval('[role="dialog"] .select-all', (el) => el.textContent.trim())
    await who.click('Já entreguei, fechar')
    await who.must(/Link de acesso gerado/, { gone: true })
    expect(!(await who.text()).includes(link), 'o link continua na tela depois de fechar')
    return new URL(link)
  }
  let first, second
  await step('dono, em 1280 px: gera o link e o entrega uma vez só', async () => {
    first = await issue(await visit(LIVE_OWNER, DESKTOP), 'conta-3-dono-1280')
  })
  await step('RH, em 375 px: gera outro, e o foco volta ao fechar sem gerar', async () => {
    second = await issue(await visit(LIVE_HR, PHONE), 'conta-4-rh-375')
    expect(second.search !== first.search, 'o segundo link é igual ao primeiro')
  })
  const define = async (link) => {
    await stranger.go(link.pathname + link.search)
    const fields = await stranger.page.waitForSelector('input[type="password"]').then(() => stranger.page.$$('input[type="password"]'))
    for (const field of fields) await field.type(LIVE_PASSWORD)
    await stranger.page.click('form button[type="submit"]')
  }
  await step('o primeiro link parou de valer', async () => {
    await define(first)
    await stranger.must(/não vale mais|inválido|expirou/i)
    await stranger.fits()
    await stranger.shot('conta-5-link-velho-375')
  })
  await step('o segundo define a senha, e a conta entra', async () => {
    await define(second)
    await stranger.page.waitForFunction(() => location.pathname !== '/definir-senha' || /senha (foi )?definida/i.test(document.body.innerText))
    const joined = await account(email)
    expect((await joined('GET', '/me')).name === person, 'a conta entrou sem o nome do convite')
  })
  await step('quem já tem senha não recebe mais link', async () => {
    const again = await visit(LIVE_HR, PHONE)
    await again.go('/configuracoes/usuarios')
    await again.must(new RegExp(email))
    expect(!(await again.page.$(`button[aria-label="Gerar novo link para ${email}"]`)), 'o botão continua lá')
  })
  const created = (await owner('GET', '/users')).find((each) => each.email === email)
  await owner('POST', `/users/${created.id}/deactivation`)

  // ── nome da unidade ──
  await step('dono: renomeia a unidade, e o seletor do topo já mostra o nome novo', async () => {
    const phone = await visit(LIVE_OWNER, PHONE)
    const renamed = `Unidade com nome comprido do roteiro ${mark}`
    const rename = async (from, to) => {
      await phone.click(`Renomear ${from}`)
      await phone.fill('[role="dialog"] input', to)
      await phone.fits()
      await phone.click('Salvar nome')
      await phone.must(new RegExp(`Unidade renomeada para ${to}`))
    }
    const header = (wanted) => phone.page.waitForFunction((name) => document.querySelector('header')?.innerText.includes(name), { timeout: TIMEOUT }, wanted)
    // Fora de uma tela de unidade, o seletor mostra a última aberta: espera ela ser lembrada.
    await phone.go(`/u/${unit.id}/equipe`)
    await phone.page.waitForFunction(() => document.querySelector('main h1')?.innerText.includes('Equipe'), { timeout: TIMEOUT })
    await phone.go('/configuracoes/unidades')
    await phone.click(`Renomear ${unit.name}`)
    await phone.click('Cancelar')
    await phone.focusReturns(`Renomear ${unit.name}`)
    await rename(unit.name, renamed)
    await header(renamed)
    await phone.fits()
    await phone.click('Trocar de unidade')
    await phone.page.waitForSelector('[role="menu"]', { timeout: TIMEOUT })
    await phone.whole(renamed)
    await phone.shot('conta-6-unidade-375')
    await phone.page.keyboard.press('Escape')
    await phone.page.waitForSelector('[role="menu"]', { hidden: true, timeout: TIMEOUT })
    await rename(renamed, unit.name)
    expect((await owner('GET', '/me')).units.some(({ id, name }) => id === unit.id && name === unit.name), 'o nome antigo não voltou')
  })
})
