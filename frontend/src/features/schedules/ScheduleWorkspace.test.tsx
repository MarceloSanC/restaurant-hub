import { screen, waitFor, within } from '@testing-library/react'
import userEvent, { type UserEvent } from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { addDays, combine, type IsoDate } from '@/shared/lib/datetime'
import { formatDayLong, formatDayShort } from '@/shared/lib/format'
import { scheduleApi } from '@/entities/schedule'
import { staffApi } from '@/entities/staff'
import { spyOnTransport } from '@/test/helpers'
import { IDS, renderPage } from '@/test/render'
import { SchedulePage } from './SchedulePage'
import { attachSession, base, CURRENT, employeeId, functionId, mount, prepare, seedWeek, UNIT } from './test-utils'

const path = '/u/:unitId/escala'
/** Um dia na visão de dia (o editor de um dia) ou a semana inteira. */
const route = (day: IsoDate, view: 'day' | 'week' = 'day') => `${base}/escala?view=${view}&date=${day}`
const MONDAY = seedWeek(0)
const DRAFT_KEY = `rh:schedule-draft:${IDS.users.manager}:${CURRENT}`
const THURSDAY = addDays(MONDAY, 3)
const FRIDAY = addDays(MONDAY, 4)
// Depois do debounce da avaliação (250 ms) + a resposta do servidor. Teto, não espera: a
// semana vazia encadeia criar → recarregar o calendário → copiar → avaliar, e com a suíte
// inteira em paralelo isso passou de 4 s.
const SLOW = { timeout: 10000 }

const panel = () => screen.getByRole('region', { name: 'Violações da edição' })
const publishButton = () => screen.getByRole('button', { name: 'Publicar escala' })
const pending = async (text: string | RegExp) =>
  within(await screen.findByRole('region', { name: 'Publicação' }, SLOW)).findByText(text, undefined, SLOW)

async function openEditor(day: IsoDate = MONDAY, account: 'manager' | 'owner' = 'manager', view: 'day' | 'week' = 'day'): Promise<UserEvent> {
  await renderPage(<SchedulePage />, { route: route(day, view), path, as: account })
  await screen.findByRole('region', { name: 'Publicação' })
  return userEvent.setup()
}

async function addBand(user: UserEvent, start: string, end: string, breakMinutes?: string) {
  await user.click(screen.getByRole('button', { name: 'Adicionar turno' }))
  const dialog = await screen.findByRole('dialog', { name: 'Adicionar turno' })
  await user.type(within(dialog).getByLabelText(/Início/), start)
  await user.type(within(dialog).getByLabelText(/Fim/), end)
  if (breakMinutes !== undefined) {
    const field = within(dialog).getByLabelText(/Intervalo \(minutos\)/)
    await user.clear(field)
    await user.type(field, breakMinutes)
  }
  return dialog
}

describe('Escala (montagem) — montar e publicar', () => {
  it('turno → função → funcionário (um diálogo abre o seguinte) → o aviso aparece → aceitar → publicar', async () => {
    await prepare('manager')
    const created = await scheduleApi.create(UNIT, { first_day: seedWeek(2) })
    mount(<SchedulePage />, { route: route(seedWeek(2)), path })
    const user = userEvent.setup()
    expect(await screen.findByText(/^Versão 1\./)).toBeInTheDocument()
    expect(created.version).toBe(1)
    expect(publishButton()).toBeDisabled()

    // 1. Turno de 11 h com 30 min de intervalo.
    const bandDialog = await addBand(user, '08:00', '19:00', '30')
    expect(within(bandDialog).getByText(/Duração de 11h/)).toBeInTheDocument()
    await user.click(within(bandDialog).getByRole('button', { name: 'Adicionar turno' }))

    // 2. "Adicionar função" abre sozinho depois do turno: 1 atendente.
    const demandDialog = await screen.findByRole('dialog', { name: 'Adicionar função' }, SLOW)
    expect(within(demandDialog).getByLabelText(/Função/)).toHaveValue(functionId(1))
    await user.click(within(demandDialog).getByRole('button', { name: 'Adicionar função' }))

    // 3. A escolha de funcionário abre sozinha depois da função: alocar a Ana.
    const assignDialog = await screen.findByRole('dialog', { name: 'Alocar em Atendente' }, SLOW)
    await user.type(within(assignDialog).getByLabelText('Buscar funcionário'), 'ana')
    await user.click(within(assignDialog).getByRole('button', { name: 'Alocar Ana Souza' }))
    const band = await screen.findByRole('article', { name: 'Turno 08:00 – 19:00' }, SLOW)
    expect(within(band).getByText('intervalo 30min')).toBeInTheDocument()
    expect(within(band).getByRole('listitem', { name: 'Função Atendente' })).toBeInTheDocument()

    // 4. O servidor devolve as horas e o aviso de teto diário; publicar fica travado até o aceite.
    expect(await within(panel()).findByText(/Ana Souza soma 10h30 no dia; o teto é 10h/, undefined, SLOW)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Ana Souza, 10h30/ })).toBeInTheDocument()
    expect(await pending('3 alterações pendentes (1 em turno, 1 em demanda, 1 em alocação)')).toBeInTheDocument()
    expect(await pending('Aceite 1 aviso para publicar.')).toBeInTheDocument()
    expect(publishButton()).toBeDisabled()

    // 5. Aceite consciente → publicar.
    await user.click(within(panel()).getByRole('checkbox', { name: /Aceito conscientemente/ }))
    await waitFor(() => expect(publishButton()).toBeEnabled())
    const spy = spyOnTransport()
    await user.click(publishButton())
    expect(await screen.findByText(/^Versão 4\./, undefined, SLOW)).toBeInTheDocument()
    expect(await pending('Nenhuma alteração pendente')).toBeInTheDocument()
    // Publicado, o lote atrasado do debounce não volta ao servidor com a versão velha (409).
    await new Promise((resolve) => setTimeout(resolve, 600))
    expect(spy.requests.filter((r) => r.url.endsWith('/evaluations'))).toEqual([])
    // Publicado, o aviso passa a ser pré-existente: aparece só como informação.
    expect(within(panel()).getByRole('region', { name: 'Já existiam na escala' })).toHaveTextContent('Ana Souza soma 10h30 no dia')

    attachSession()
    const stored = await scheduleApi.get(UNIT, created.schedule_id)
    expect(stored.summary.version).toBe(4)
    expect(stored.bands[0]?.demands[0]?.assignments[0]).toMatchObject({ display_name: 'Ana Souza', worked_minutes: 630 })
  })

  it('bloqueio (indisponibilidade) impede publicar até ser desfeito; o que já existia só informa', async () => {
    const user = await openEditor(THURSDAY)
    // A semana da semente já tem violações gravadas — nenhuma trava a edição.
    expect(within(panel()).getByRole('region', { name: 'Já existiam na escala' })).toHaveTextContent('7')
    expect(within(panel()).getByText('Nenhuma alteração pendente.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Alocar em Atendente, turno 11:00 – 15:30' }))
    const dialog = await screen.findByRole('dialog', { name: 'Alocar em Atendente' })
    const elaine = within(dialog).getByRole('button', { name: 'Alocar Elaine Prado' })
    expect(within(elaine).getByText('Indisponível neste horário')).toBeInTheDocument()
    // Quem já está no turno não pode entrar de novo; quem não tem a função leva o alerta.
    expect(within(dialog).getByRole('button', { name: 'Alocar Isabela Costa' })).toBeDisabled()
    expect(within(within(dialog).getByRole('button', { name: 'Alocar Diego Rocha' })).getByText('Não tem esta função')).toBeInTheDocument()
    await user.click(elaine)

    const blocking = await within(panel()).findByRole('region', { name: 'Bloqueios' }, SLOW)
    expect(blocking).toHaveTextContent('Elaine Prado está indisponível em parte do turno (4h30)')
    expect(await pending('Corrija 1 bloqueio para publicar.')).toBeInTheDocument()
    expect(publishButton()).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Desfazer' }))
    expect(await pending('Nenhuma alteração pendente')).toBeInTheDocument()
    expect(within(panel()).queryByRole('region', { name: 'Bloqueios' })).not.toBeInTheDocument()
  })
})

describe('Escala (montagem) — conflito de versão', () => {
  const external = () =>
    scheduleApi.publish(UNIT, CURRENT, {
      expected_version: 7,
      operations: [{ op: 'enable_band', band_id: 'por-fora', start: combine(MONDAY, '06:00'), end: combine(MONDAY, '09:00'), break_minutes: 0 }],
      acknowledgements: [],
    })

  it('ao publicar: oferece recarregar e REAPLICAR o lote sobre a versão nova', async () => {
    const user = await openEditor(MONDAY)
    await user.click(screen.getByRole('button', { name: 'Aumentar vagas de Caixa' }))
    expect(await pending('1 alteração pendente (1 em demanda)')).toBeInTheDocument()
    await waitFor(() => expect(publishButton()).toBeEnabled(), SLOW)

    attachSession()
    await external() // outra gerente publica: a versão vai a 8
    await user.click(publishButton())
    const conflict = await screen.findByText('A escala foi alterada por outra pessoa (versão 7 → 8)')
    expect(conflict).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Recarregar e reaplicar minhas alterações' }))
    expect(await screen.findByText(/^Versão 8\./, undefined, SLOW)).toBeInTheDocument()
    expect(await screen.findByRole('article', { name: 'Turno 06:00 – 09:00' }, SLOW)).toBeInTheDocument() // o que a outra publicou
    expect(await pending('1 alteração pendente (1 em demanda)')).toBeInTheDocument() // o meu lote continua
    await waitFor(() => expect(publishButton()).toBeEnabled(), SLOW)
    await user.click(publishButton())
    expect(await screen.findByText(/^Versão 9\./, undefined, SLOW)).toBeInTheDocument()
  })

  it('na avaliação ao vivo: oferece recarregar e DESCARTAR', async () => {
    const user = await openEditor(MONDAY)
    attachSession()
    await external()
    await user.click(screen.getByRole('button', { name: 'Aumentar vagas de Caixa' }))
    expect(await screen.findByText('A escala foi alterada por outra pessoa (versão 7 → 8)', undefined, SLOW)).toBeInTheDocument()
    expect(publishButton()).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Recarregar e descartar' }))
    expect(await screen.findByText(/^Versão 8\./, undefined, SLOW)).toBeInTheDocument()
    expect(await pending('Nenhuma alteração pendente')).toBeInTheDocument()
    expect(screen.queryByText(/A escala foi alterada por outra pessoa/)).not.toBeInTheDocument()
  })
})

describe('Escala (montagem) — recusas do servidor', () => {
  it('alteração recusada (turno com horário repetido): mostra o motivo e desfaz', async () => {
    const user = await openEditor(MONDAY)
    const dialog = await addBand(user, '11:00', '15:30')
    await user.click(within(dialog).getByRole('button', { name: 'Adicionar turno' }))
    const alert = await screen.findByRole('alert', undefined, SLOW)
    expect(alert).toHaveTextContent('A última alteração foi recusada')
    expect(alert).toHaveTextContent('A escala já tem uma faixa com esse par (início, fim)')
    expect(await pending('Resolva a alteração recusada para publicar.')).toBeInTheDocument()
    await user.click(within(alert).getByRole('button', { name: 'Desfazer a última alteração' }))
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument())
    expect(await pending('Nenhuma alteração pendente')).toBeInTheDocument()
  })

  it('função presa só por desligados: desaloca os invisíveis no mesmo lote e remove', async () => {
    const user = await openEditor(FRIDAY)
    const dinner = () => screen.getByRole('article', { name: 'Turno 18:00 – 01:00 (+1)' })
    // A Karina (desligada) ocupa uma vaga que a tela não mostra. Desaloca as duas visíveis…
    for (const name of ['Ana Souza', 'Gabriela Teixeira']) {
      await user.click(within(dinner()).getByRole('button', { name: new RegExp(`^${name}, 6h30`) }))
      const dialog = await screen.findByRole('dialog', { name })
      await user.click(within(dialog).getByRole('button', { name: 'Desalocar' }))
      await waitFor(() => expect(within(dinner()).queryByRole('button', { name: new RegExp(`^${name},`) })).not.toBeInTheDocument(), SLOW)
    }
    // …e tenta retirar a demanda: o servidor recusa com os ids das alocações de desligados.
    const remove = within(dinner()).getByRole('button', { name: 'Retirar Atendente do turno' })
    await waitFor(() => expect(remove).toBeEnabled(), SLOW)
    await user.click(remove)
    expect(await screen.findByText('A remoção está presa por alocações de funcionários desligados', undefined, SLOW)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Desalocar 1 desligado e remover' }))
    await waitFor(() => expect(within(dinner()).queryByRole('listitem', { name: 'Função Atendente' })).not.toBeInTheDocument(), SLOW)
    expect(await pending('4 alterações pendentes (1 em demanda, 3 em alocações)')).toBeInTheDocument()
    expect(screen.queryByText(/presa por alocações/)).not.toBeInTheDocument()
  })

  it('publicação recusada porque o aviso piorou depois do aceite: explica e atualiza o painel', async () => {
    await prepare('owner')
    const created = await scheduleApi.create(UNIT, { first_day: seedWeek(2) })
    expect(created.version).toBe(1)
    mount(<SchedulePage />, { route: route(seedWeek(2)), path })
    const user = userEvent.setup()
    await screen.findByRole('region', { name: 'Publicação' })
    const dialog = await addBand(user, '08:00', '19:00', '30')
    await user.click(within(dialog).getByRole('button', { name: 'Adicionar turno' }))
    await user.click(within(await screen.findByRole('dialog', { name: 'Adicionar função' }, SLOW)).getByRole('button', { name: 'Adicionar função' }))
    await user.click(within(await screen.findByRole('dialog', { name: 'Alocar em Atendente' }, SLOW)).getByRole('button', { name: 'Alocar Ana Souza' }))
    await user.click(await within(panel()).findByRole('checkbox', { name: /Aceito conscientemente/ }, SLOW))
    await waitFor(() => expect(publishButton()).toBeEnabled(), SLOW)

    // O dono baixa o teto diário para 8 h: o mesmo aviso agora é maior do que o aceito.
    attachSession()
    const settings = await scheduleApi.getSettings()
    await scheduleApi.updateSettings({ ...settings, validation: { ...settings.validation, daily_cap_minutes: 480 }, expected_version: settings.version })
    await user.click(publishButton())
    expect(await screen.findByText(/O servidor recusou a publicação: 1 aviso sem aceite/)).toBeInTheDocument()
    // O painel reavalia: a medida nova aparece e o aceite antigo não vale mais.
    expect(await within(panel()).findByText(/o teto é 8h/, undefined, SLOW)).toBeInTheDocument()
    expect(within(panel()).getByRole('checkbox', { name: /Aceito conscientemente/ })).not.toBeChecked()
    expect(publishButton()).toBeDisabled()
  })

  it('publicação recusada por bloqueio que surgiu depois da avaliação (indisponibilidade cadastrada nesse meio-tempo)', async () => {
    const user = await openEditor(MONDAY)
    await user.click(screen.getByRole('button', { name: 'Alocar em Caixa, turno 11:00 – 15:30' }))
    await user.click(within(await screen.findByRole('dialog', { name: 'Alocar em Caixa' })).getByRole('button', { name: 'Alocar Fábio Nunes' }))
    // Dois avisos: fora da função e descanso curto depois do jantar de domingo.
    for (const box of await within(panel()).findAllByRole('checkbox', { name: /Aceito conscientemente/ }, SLOW)) await user.click(box)
    await waitFor(() => expect(publishButton()).toBeEnabled(), SLOW)

    attachSession()
    await staffApi.registerUnavailability(UNIT, employeeId(6), { start: combine(MONDAY, '00:00'), end: combine(MONDAY, '23:00') })
    await user.click(publishButton())
    expect(await screen.findByText(/O servidor recusou a publicação: 1 bloqueio introduzido/)).toBeInTheDocument()
    expect(await within(panel()).findByRole('region', { name: 'Bloqueios' }, SLOW)).toHaveTextContent('Fábio Nunes está indisponível')
  })
})

describe('Escala (montagem) — ajustes', () => {
  it('editar horário e intervalo do turno; desabilitar só sem gente alocada', async () => {
    const user = await openEditor(MONDAY)
    await user.click(screen.getByRole('button', { name: 'Ações do turno 11:00 – 15:30' }))
    expect(await screen.findByRole('menuitem', { name: /Desabilitar turno \(desaloque as pessoas antes\)/ })).toHaveAttribute('aria-disabled', 'true')
    await user.click(screen.getByRole('menuitem', { name: 'Editar horário e intervalo' }))
    const dialog = await screen.findByRole('dialog', { name: 'Editar turno' })
    const end = within(dialog).getByLabelText(/Fim/)
    const breakField = within(dialog).getByLabelText(/Intervalo \(minutos\)/)
    expect(end).toHaveValue('15:30')
    expect(breakField).toHaveValue(30)

    // O intervalo tem de caber na duração do turno.
    await user.clear(breakField)
    await user.type(breakField, '600')
    await user.click(within(dialog).getByRole('button', { name: 'Aplicar ao turno' }))
    expect(await within(dialog).findByText(/O intervalo precisa ser menor que a duração do turno \(4h30\)/)).toBeInTheDocument()

    await user.clear(end)
    await user.type(end, '16:00')
    await user.clear(breakField)
    await user.type(breakField, '45')
    await user.click(within(dialog).getByRole('button', { name: 'Aplicar ao turno' }))
    const band = await screen.findByRole('article', { name: 'Turno 11:00 – 16:00' }, SLOW)
    expect(within(band).getByText('intervalo 45min')).toBeInTheDocument()
    // As horas vêm do servidor: 5 h − 45 min.
    expect(within(band).getByRole('button', { name: /^Carla Mendes, 4h15/ })).toBeInTheDocument()
    expect(await pending('2 alterações pendentes (2 em turnos)')).toBeInTheDocument()
  })

  it('turno criado e desabilitado no mesmo lote some sem deixar alteração; formulário valida as horas', async () => {
    const user = await openEditor(MONDAY)
    await user.click(screen.getByRole('button', { name: 'Adicionar turno' }))
    const empty = await screen.findByRole('dialog', { name: 'Adicionar turno' })
    await user.click(within(empty).getByRole('button', { name: 'Adicionar turno' }))
    expect(await within(empty).findByText('Informe o horário de início.')).toBeInTheDocument()
    expect(within(empty).getByText('Informe o horário de fim.')).toBeInTheDocument()
    // Madrugada: antes do corte o turno cai no dia civil seguinte e ainda conta para a segunda.
    await user.type(within(empty).getByLabelText(/Início/), '02:00')
    await user.type(within(empty).getByLabelText(/Fim/), '04:00')
    expect(within(empty).getByText(/Começa na madrugada de .* e conta para este dia \(corte às 05:00\)/)).toBeInTheDocument()
    await user.click(within(empty).getByRole('button', { name: 'Adicionar turno' }))

    // O "Adicionar função" abre sozinho; aqui a gerente desiste dele.
    await user.click(within(await screen.findByRole('dialog', { name: 'Adicionar função' }, SLOW)).getByRole('button', { name: 'Cancelar' }))
    const band = await screen.findByRole('article', { name: 'Turno 02:00 – 04:00' }, SLOW)
    expect(within(band).getByText('sem intervalo')).toBeInTheDocument()
    expect(await pending('1 alteração pendente (1 em turno)')).toBeInTheDocument()
    await user.click(within(band).getByRole('button', { name: 'Ações do turno 02:00 – 04:00' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Desabilitar turno' }))
    await waitFor(() => expect(screen.queryByRole('article', { name: 'Turno 02:00 – 04:00' })).not.toBeInTheDocument())
    expect(await pending('Nenhuma alteração pendente')).toBeInTheDocument()
  })

  it('quantidade da função pelo +/−, retirar função vazia e descartar o lote', async () => {
    const user = await openEditor(MONDAY)
    const cashier = () => screen.getByRole('listitem', { name: 'Função Caixa' })
    expect(within(cashier()).getByLabelText('1 vagas de Caixa')).toBeInTheDocument()
    await user.click(within(cashier()).getByRole('button', { name: 'Aumentar vagas de Caixa' }))
    await user.click(within(cashier()).getByRole('button', { name: 'Aumentar vagas de Caixa' }))
    // Dois cliques seguidos viram UMA operação com o valor final.
    expect(within(cashier()).getByLabelText('3 vagas de Caixa')).toBeInTheDocument()
    expect(await pending('1 alteração pendente (1 em demanda)')).toBeInTheDocument()
    await waitFor(() => expect(within(cashier()).getByTitle(/0 de 3/)).toBeInTheDocument(), SLOW)

    await user.click(within(cashier()).getByRole('button', { name: 'Retirar Caixa do turno' }))
    await waitFor(() => expect(screen.queryByRole('listitem', { name: 'Função Caixa' })).not.toBeInTheDocument(), SLOW)
    // Demanda com gente alocada não pode ser retirada.
    expect(within(screen.getByRole('listitem', { name: 'Função Cozinheiro' })).getByRole('button', { name: 'Retirar Cozinheiro do turno' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Descartar alterações' }))
    const confirm = await screen.findByRole('alertdialog')
    expect(confirm).toHaveTextContent('a escala volta a ser a versão 7')
    await user.click(within(confirm).getByRole('button', { name: 'Descartar alterações' }))
    expect(await screen.findByRole('listitem', { name: 'Função Caixa' })).toBeInTheDocument()
    expect(await pending('Nenhuma alteração pendente')).toBeInTheDocument()
  })

  it('alocação: extra (não conta para a carga) e intervalo próprio, com o aviso de divergência', async () => {
    const user = await openEditor(MONDAY)
    await user.click(screen.getByRole('button', { name: /^Carla Mendes, 4h/ }))
    const dialog = await screen.findByRole('dialog', { name: 'Carla Mendes' })
    await user.click(within(dialog).getByRole('switch', { name: 'Conta para a carga contratada' }))
    await user.click(within(dialog).getByRole('radio', { name: 'Intervalo próprio' }))
    const own = within(dialog).getByLabelText('Intervalo próprio (minutos)')
    expect(own).toHaveValue(30)
    await user.clear(own)
    await user.click(within(dialog).getByRole('button', { name: 'Aplicar' }))
    expect(await within(dialog).findByText(/Informe o intervalo em minutos inteiros/)).toBeInTheDocument()
    await user.type(own, '999')
    await user.click(within(dialog).getByRole('button', { name: 'Aplicar' }))
    expect(await within(dialog).findByText(/O intervalo precisa ser menor que a duração do turno/)).toBeInTheDocument()
    await user.clear(own)
    await user.type(own, '10')
    await user.click(within(dialog).getByRole('button', { name: 'Aplicar' }))

    const chip = await screen.findByRole('button', { name: /^Carla Mendes, 4h20/ }, SLOW)
    expect(within(chip).getByText('extra')).toBeInTheDocument()
    expect(within(chip).getByText('intervalo 10min')).toBeInTheDocument()
    expect(await within(panel()).findByText(/Carla Mendes tem intervalo de 10min; o turno declara 30min/)).toBeInTheDocument()

    // Voltar a herdar o intervalo e a contar para a carga apaga os dois ajustes.
    await user.click(chip)
    const again = await screen.findByRole('dialog', { name: 'Carla Mendes' })
    await user.click(within(again).getByRole('switch', { name: 'Conta para a carga contratada' }))
    await user.click(within(again).getByRole('radio', { name: /Herdar o do turno/ }))
    await user.click(within(again).getByRole('button', { name: 'Aplicar' }))
    expect(await pending('Nenhuma alteração pendente')).toBeInTheDocument()
  })

  it('função: só as que o turno ainda não tem; segue direto para alocar, como extra', async () => {
    const user = await openEditor(MONDAY)
    await user.click(screen.getByRole('button', { name: 'Adicionar função' }))
    const dialog = await screen.findByRole('dialog', { name: 'Adicionar função' })
    // O almoço já tem atendente, auxiliar, caixa e cozinheiro: sobram bartender e pizzaiolo.
    expect(within(dialog).getAllByRole('option').map((o) => o.textContent)).toEqual(['Bartender', 'Pizzaiolo'])
    const quantity = within(dialog).getByLabelText(/Quantidade de pessoas/)
    await user.clear(quantity)
    await user.click(within(dialog).getByRole('button', { name: 'Adicionar função' }))
    expect(await within(dialog).findByText('Informe quantas pessoas.')).toBeInTheDocument()
    await user.type(quantity, '2')
    await user.click(within(dialog).getByRole('button', { name: 'Adicionar função' }))
    // A escolha de funcionário abre sozinha com a função nova.
    const assign = await screen.findByRole('dialog', { name: 'Alocar em Bartender' }, SLOW)
    await user.type(within(assign).getByLabelText('Buscar funcionário'), 'zzz')
    expect(within(assign).getByText('Ninguém encontrado com esse nome.')).toBeInTheDocument()
    await user.clear(within(assign).getByLabelText('Buscar funcionário'))
    await user.click(within(assign).getByRole('checkbox', { name: /Alocar como extra/ }))
    await user.click(within(assign).getByRole('button', { name: 'Alocar Diego Rocha' }))
    const chip = await screen.findByRole('button', { name: /^Diego Rocha, 4h/ }, SLOW)
    expect(within(chip).getByText('extra')).toBeInTheDocument()
    expect(screen.getByRole('listitem', { name: 'Função Bartender' })).toBeInTheDocument()
  })
})

describe('Escala (montagem) — tela única', () => {
  it('semana: sete cartões de dia, cada um com "Adicionar turno" e "Copiar da última semana" no fim', async () => {
    await openEditor(MONDAY, 'manager', 'week')
    for (let i = 0; i < 7; i++) {
      const day = addDays(MONDAY, i)
      const buttons = within(screen.getByRole('region', { name: formatDayLong(day) })).getAllByRole('button')
      expect(buttons.at(-2)).toHaveAccessibleName('Adicionar turno')
      expect(buttons.at(-1)).toHaveAccessibleName(`Copiar para ${formatDayLong(day)} os turnos de ${formatDayShort(addDays(day, -7))}`)
    }
    // Cada turno oferece "Adicionar função" (antes "Adicionar demanda").
    expect(screen.getAllByRole('button', { name: 'Adicionar função' }).length).toBeGreaterThan(7)
  })

  it('rascunho: ir para outra semana e voltar mantém o que estava pendente', async () => {
    const user = await openEditor(MONDAY)
    await user.click(screen.getByRole('button', { name: 'Aumentar vagas de Caixa' }))
    expect(await pending('1 alteração pendente (1 em demanda)')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Semana' }))
    await user.click(screen.getByRole('button', { name: 'Próximo período' }))
    expect(await screen.findByText(/Esta semana ainda não tem escala/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Período anterior' }))

    expect(await screen.findByText('Rascunho recuperado')).toBeInTheDocument()
    expect(await pending('1 alteração pendente (1 em demanda)')).toBeInTheDocument()
    expect(window.localStorage.getItem(DRAFT_KEY)).toContain('change_demand_quantity')

    // Descartar apaga o rascunho.
    await user.click(screen.getByRole('button', { name: 'Descartar alterações' }))
    await user.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Descartar alterações' }))
    expect(await pending('Nenhuma alteração pendente')).toBeInTheDocument()
    expect(window.localStorage.getItem(DRAFT_KEY)).toBeNull()
  })

  it('rascunho de outra versão (alguém publicou depois): não volta, e a gerente é avisada', async () => {
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ version: 6, batch: [{ op: 'change_demand_quantity', demand_id: 'x', quantity: 3 }], accepted: {} }))
    const user = await openEditor(MONDAY)
    expect(await screen.findByText('Seu rascunho desta semana foi descartado')).toBeInTheDocument()
    expect(screen.getByText(/seu rascunho era da versão 6; a escala está na versão 7/)).toBeInTheDocument()
    expect(await pending('Nenhuma alteração pendente')).toBeInTheDocument()
    await waitFor(() => expect(window.localStorage.getItem(DRAFT_KEY)).toBeNull())
    await user.click(screen.getByRole('button', { name: 'Entendi' }))
    expect(screen.queryByText('Seu rascunho desta semana foi descartado')).not.toBeInTheDocument()
  })

  it('rascunho é de quem montou: outra pessoa no mesmo navegador não o recebe', async () => {
    const ownerKey = `rh:schedule-draft:${IDS.users.owner}:${CURRENT}`
    window.localStorage.setItem(ownerKey, JSON.stringify({ version: 7, batch: [{ op: 'change_demand_quantity', demand_id: 'x', quantity: 3 }], accepted: {} }))
    await openEditor(MONDAY, 'manager')
    expect(await pending('Nenhuma alteração pendente')).toBeInTheDocument()
    expect(screen.queryByText('Rascunho recuperado')).not.toBeInTheDocument()
    expect(window.localStorage.getItem(ownerKey)).not.toBeNull()
  })

  it('semana sem escala: "Adicionar turno" cria a escala no mesmo clique e abre o turno', async () => {
    const user = await openWeekWithoutSchedule()
    const tuesday = addDays(seedWeek(1), 1)
    await user.click(within(screen.getByRole('region', { name: formatDayLong(tuesday) })).getByRole('button', { name: 'Adicionar turno' }))
    const dialog = await screen.findByRole('dialog', { name: 'Adicionar turno' }, SLOW)
    expect(dialog).toHaveTextContent(formatDayLong(tuesday))
    await user.type(within(dialog).getByLabelText(/Início/), '08:00')
    await user.type(within(dialog).getByLabelText(/Fim/), '12:00')
    await user.click(within(dialog).getByRole('button', { name: 'Adicionar turno' }))
    await user.click(within(await screen.findByRole('dialog', { name: 'Adicionar função' }, SLOW)).getByRole('button', { name: 'Cancelar' }))
    const day = screen.getByRole('region', { name: formatDayLong(tuesday) })
    expect(await within(day).findByRole('article', { name: 'Turno 08:00 – 12:00' }, SLOW)).toBeInTheDocument()
    expect(await pending('1 alteração pendente (1 em turno)')).toBeInTheDocument()
    expect(screen.getByText(/^Versão 1\./)).toBeInTheDocument()
  })

  it('semana sem escala: "Copiar semana anterior" cria a escala e traz turnos, funções e pessoas no mesmo dia da semana', async () => {
    const user = await openWeekWithoutSchedule()
    await user.click(screen.getByRole('button', { name: 'Copiar semana anterior' }))
    expect(await pending(/^\d+ alterações pendentes/)).toBeInTheDocument()
    const tuesday = screen.getByRole('region', { name: formatDayLong(addDays(seedWeek(1), 1)) })
    const lunch = await within(tuesday).findByRole('article', { name: 'Turno 11:00 – 15:30' }, SLOW)
    expect(within(lunch).getByRole('listitem', { name: 'Função Atendente' })).toBeInTheDocument()
    // A segunda da semana anterior só tinha almoço: a cópia respeita o dia da semana.
    expect(within(screen.getByRole('region', { name: formatDayLong(seedWeek(1)) })).getAllByRole('article')).toHaveLength(1)
    // Nada foi publicado: a escala nova continua na versão 1 até a gerente conferir.
    expect(screen.getByText(/^Versão 1\./)).toBeInTheDocument()
  })

  it('semana sem escala: "Copiar da última semana" no cartão cria a escala e traz só aquele dia', async () => {
    const user = await openWeekWithoutSchedule()
    const tuesdayDay = addDays(seedWeek(1), 1)
    const tuesday = screen.getByRole('region', { name: formatDayLong(tuesdayDay) })
    await user.click(within(tuesday).getByRole('button', { name: new RegExp(`^Copiar para ${formatDayLong(tuesdayDay)}`) }))
    // A escala é criada e o editor monta no lugar dos cartões vazios.
    const lunch = await screen.findByRole('article', { name: 'Turno 11:00 – 15:30' }, SLOW)
    const copied = within(screen.getByRole('region', { name: formatDayLong(tuesdayDay) })).getAllByRole('article')
    expect(copied).toContain(lunch)
    expect(within(lunch).getByRole('listitem', { name: 'Função Atendente' })).toBeInTheDocument()
    // Só a terça: nenhum outro dia ganhou turno.
    expect(screen.getAllByRole('article')).toHaveLength(copied.length)
    expect(screen.getByText(/^Versão 1\./)).toBeInTheDocument()
  })

  it('cartão de dia que já tem turno: copia o mesmo dia da semana anterior sem duplicar', async () => {
    const user = await openEditor(MONDAY, 'manager', 'week')
    const friday = () => screen.getByRole('region', { name: formatDayLong(FRIDAY) })
    const before = within(friday()).queryAllByRole('article').length
    await user.click(within(friday()).getByRole('button', { name: new RegExp(`^Copiar para ${formatDayLong(FRIDAY)}`) }))
    // A cópia termina (botão volta) sem duplicar: turno no mesmo horário não entra de novo.
    const copyButton = () => within(friday()).getByRole('button', { name: new RegExp(`^Copiar para ${formatDayLong(FRIDAY)}`) })
    await waitFor(() => expect(copyButton()).toBeEnabled(), SLOW)
    const times = within(friday()).queryAllByRole('article').map((a) => a.getAttribute('aria-label'))
    expect(times).toHaveLength(new Set(times).size)
    expect(times.length).toBeGreaterThanOrEqual(before)
  })

  it('semana que já tem turnos: confirma e acrescenta só os que faltam', async () => {
    await prepare('manager')
    const created = await scheduleApi.create(UNIT, { first_day: seedWeek(1) })
    expect(created.version).toBe(1)
    mount(<SchedulePage />, { route: route(seedWeek(1), 'week'), path })
    const user = userEvent.setup()
    await screen.findByRole('region', { name: 'Publicação' })
    const monday = screen.getByRole('region', { name: formatDayLong(seedWeek(1)) })
    await user.click(within(monday).getByRole('button', { name: 'Adicionar turno' }))
    const dialog = await screen.findByRole('dialog', { name: 'Adicionar turno' })
    await user.type(within(dialog).getByLabelText(/Início/), '11:00')
    await user.type(within(dialog).getByLabelText(/Fim/), '15:30')
    await user.click(within(dialog).getByRole('button', { name: 'Adicionar turno' }))
    await user.click(within(await screen.findByRole('dialog', { name: 'Adicionar função' }, SLOW)).getByRole('button', { name: 'Cancelar' }))
    expect(await pending('1 alteração pendente (1 em turno)')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Copiar semana anterior' }))
    const confirm = await screen.findByRole('alertdialog')
    expect(confirm).toHaveTextContent('Esta semana já tem turnos')
    await user.click(within(confirm).getByRole('button', { name: 'Copiar semana anterior' }))
    // O almoço de segunda já existia: não duplica.
    await waitFor(() => expect(within(monday).getAllByRole('article', { name: 'Turno 11:00 – 15:30' })).toHaveLength(1), SLOW)
    expect(await within(screen.getByRole('region', { name: formatDayLong(addDays(seedWeek(1), 1)) })).findAllByRole('article', undefined, SLOW)).toHaveLength(2)
  })

  it('auto-preenchimento: revisa a proposta e aplica ao lote pendente', async () => {
    const user = await openEditor(MONDAY)
    await user.click(screen.getByRole('button', { name: 'Preencher automaticamente' }))
    const dialog = await screen.findByRole('dialog', { name: 'Preencher automaticamente' })
    expect(await within(dialog).findByRole('region', { name: 'Alocações propostas' })).toHaveTextContent('Alocações propostas (5)')
    await user.click(within(dialog).getByRole('button', { name: /Aplicar proposta/ }))
    expect(await pending('5 alterações pendentes (5 em alocações)')).toBeInTheDocument()
    await waitFor(() => expect(publishButton()).toBeEnabled(), SLOW)
  })

  it('imprimir leva à folha da escala da semana', async () => {
    await openEditor(MONDAY)
    expect(screen.getByRole('link', { name: 'Imprimir' })).toHaveAttribute('href', `${base}/escala/${CURRENT}/imprimir`)
  })
})

async function openWeekWithoutSchedule(): Promise<UserEvent> {
  await renderPage(<SchedulePage />, { route: route(seedWeek(1), 'week'), path, as: 'manager' })
  expect(await screen.findByText(/Esta semana ainda não tem escala/)).toBeInTheDocument()
  return userEvent.setup()
}
