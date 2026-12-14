import { screen, waitFor, within } from '@testing-library/react'
import userEvent, { type UserEvent } from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { addDays, combine, type IsoDate } from '@/shared/lib/datetime'
import { formatDayLong } from '@/shared/lib/format'
import { scheduleApi } from '@/entities/schedule'
import { staffApi } from '@/entities/staff'
import { spyOnTransport } from '@/test/helpers'
import { renderPage } from '@/test/render'
import { ScheduleEditorPage } from './ScheduleEditorPage'
import { attachSession, base, CURRENT, employeeId, functionId, mount, mountInDataRouter, prepare, seedWeek, UNIT } from './test-utils'

const path = '/u/:unitId/escalas/:scheduleId/editar'
const route = (scheduleId: string, day?: IsoDate | 'semana') => `${base}/escalas/${scheduleId}/editar${day ? `?dia=${day}` : ''}`
const MONDAY = seedWeek(0)
const THURSDAY = addDays(MONDAY, 3)
const FRIDAY = addDays(MONDAY, 4)
// Depois do debounce da avaliação (250 ms) + a resposta do servidor.
const SLOW = { timeout: 4000 }

const panel = () => screen.getByRole('region', { name: 'Violações da edição' })
const publishButton = () => screen.getByRole('button', { name: 'Publicar escala' })
const pending = (text: string | RegExp) => within(screen.getByRole('region', { name: 'Publicação' })).findByText(text, undefined, SLOW)

async function openEditor(day: IsoDate | 'semana' = MONDAY, account: 'manager' | 'owner' = 'manager'): Promise<UserEvent> {
  await renderPage(<ScheduleEditorPage />, { route: route(CURRENT, day), path, as: account })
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

describe('ScheduleEditorPage — montar e publicar', () => {
  it('turno → demanda → alocar → o aviso aparece → aceitar → publicar: a versão sobe', async () => {
    await prepare('manager')
    const created = await scheduleApi.create(UNIT, { first_day: seedWeek(2) })
    mount(<ScheduleEditorPage />, { route: route(created.schedule_id, seedWeek(2)), path })
    const user = userEvent.setup()
    expect(await screen.findByText(/^Versão 1\./)).toBeInTheDocument()
    expect(publishButton()).toBeDisabled()

    // 1. Turno de 11 h com 30 min de intervalo.
    const bandDialog = await addBand(user, '08:00', '19:00', '30')
    expect(within(bandDialog).getByText(/Duração de 11h/)).toBeInTheDocument()
    await user.click(within(bandDialog).getByRole('button', { name: 'Adicionar turno' }))
    const band = await screen.findByRole('article', { name: 'Turno 08:00 – 19:00' }, SLOW)
    expect(within(band).getByText('intervalo 30min')).toBeInTheDocument()

    // 2. Demanda de 1 atendente.
    await user.click(within(band).getByRole('button', { name: 'Adicionar demanda' }))
    const demandDialog = await screen.findByRole('dialog', { name: 'Adicionar demanda' })
    expect(within(demandDialog).getByLabelText(/Função/)).toHaveValue(functionId(1))
    await user.click(within(demandDialog).getByRole('button', { name: 'Adicionar demanda' }))
    expect(await screen.findByRole('listitem', { name: 'Demanda de Atendente' }, SLOW)).toBeInTheDocument()

    // 3. Alocar a Ana.
    await user.click(screen.getByRole('button', { name: /^Alocar em Atendente/ }))
    const assignDialog = await screen.findByRole('dialog', { name: 'Alocar em Atendente' })
    await user.type(within(assignDialog).getByLabelText('Buscar funcionário'), 'ana')
    await user.click(within(assignDialog).getByRole('button', { name: 'Alocar Ana Souza' }))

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

  it('RH não edita: vê o aviso e o caminho para a consulta', async () => {
    await renderPage(<ScheduleEditorPage />, { route: route(CURRENT), path, as: 'hr' })
    expect(await screen.findByText('Seu papel só consulta a escala')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Abrir a escala' })).toHaveAttribute('href', `${base}/escalas/${CURRENT}`)
    expect(screen.queryByRole('button', { name: 'Publicar escala' })).not.toBeInTheDocument()
  })

  it('escala inexistente cai no erro de leitura', async () => {
    await renderPage(<ScheduleEditorPage />, { route: route('nao-existe'), path, as: 'manager' })
    expect(await screen.findByText(/Escala não encontrada/)).toBeInTheDocument()
  })
})

describe('ScheduleEditorPage — conflito de versão', () => {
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

describe('ScheduleEditorPage — recusas do servidor', () => {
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

  it('demanda presa só por desligados: desaloca os invisíveis no mesmo lote e remove', async () => {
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
    const remove = within(dinner()).getByRole('button', { name: 'Retirar demanda de Atendente' })
    await waitFor(() => expect(remove).toBeEnabled(), SLOW)
    await user.click(remove)
    expect(await screen.findByText('A remoção está presa por alocações de funcionários desligados', undefined, SLOW)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Desalocar 1 desligado e remover' }))
    await waitFor(() => expect(within(dinner()).queryByRole('listitem', { name: 'Demanda de Atendente' })).not.toBeInTheDocument(), SLOW)
    expect(await pending('4 alterações pendentes (1 em demanda, 3 em alocações)')).toBeInTheDocument()
    expect(screen.queryByText(/presa por alocações/)).not.toBeInTheDocument()
  })

  it('publicação recusada porque o aviso piorou depois do aceite: explica e atualiza o painel', async () => {
    await prepare('owner')
    const created = await scheduleApi.create(UNIT, { first_day: seedWeek(2) })
    mount(<ScheduleEditorPage />, { route: route(created.schedule_id, seedWeek(2)), path })
    const user = userEvent.setup()
    await screen.findByRole('region', { name: 'Publicação' })
    const dialog = await addBand(user, '08:00', '19:00', '30')
    await user.click(within(dialog).getByRole('button', { name: 'Adicionar turno' }))
    await user.click(await screen.findByRole('button', { name: 'Adicionar demanda' }, SLOW))
    await user.click(within(await screen.findByRole('dialog', { name: 'Adicionar demanda' })).getByRole('button', { name: 'Adicionar demanda' }))
    await user.click(await screen.findByRole('button', { name: /^Alocar em Atendente/ }, SLOW))
    await user.click(within(await screen.findByRole('dialog', { name: 'Alocar em Atendente' })).getByRole('button', { name: 'Alocar Ana Souza' }))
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

describe('ScheduleEditorPage — ajustes', () => {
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

    const band = await screen.findByRole('article', { name: 'Turno 02:00 – 04:00' }, SLOW)
    expect(within(band).getByText('sem intervalo')).toBeInTheDocument()
    expect(await pending('1 alteração pendente (1 em turno)')).toBeInTheDocument()
    await user.click(within(band).getByRole('button', { name: 'Ações do turno 02:00 – 04:00' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Desabilitar turno' }))
    await waitFor(() => expect(screen.queryByRole('article', { name: 'Turno 02:00 – 04:00' })).not.toBeInTheDocument())
    expect(await pending('Nenhuma alteração pendente')).toBeInTheDocument()
  })

  it('quantidade da demanda pelo +/−, retirar demanda vazia e descartar o lote', async () => {
    const user = await openEditor(MONDAY)
    const cashier = () => screen.getByRole('listitem', { name: 'Demanda de Caixa' })
    expect(within(cashier()).getByLabelText('1 vagas de Caixa')).toBeInTheDocument()
    await user.click(within(cashier()).getByRole('button', { name: 'Aumentar vagas de Caixa' }))
    await user.click(within(cashier()).getByRole('button', { name: 'Aumentar vagas de Caixa' }))
    // Dois cliques seguidos viram UMA operação com o valor final.
    expect(within(cashier()).getByLabelText('3 vagas de Caixa')).toBeInTheDocument()
    expect(await pending('1 alteração pendente (1 em demanda)')).toBeInTheDocument()
    await waitFor(() => expect(within(cashier()).getByTitle(/0 de 3/)).toBeInTheDocument(), SLOW)

    await user.click(within(cashier()).getByRole('button', { name: 'Retirar demanda de Caixa' }))
    await waitFor(() => expect(screen.queryByRole('listitem', { name: 'Demanda de Caixa' })).not.toBeInTheDocument(), SLOW)
    // Demanda com gente alocada não pode ser retirada.
    expect(within(screen.getByRole('listitem', { name: 'Demanda de Cozinheiro' })).getByRole('button', { name: 'Retirar demanda de Cozinheiro' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Descartar alterações' }))
    const confirm = await screen.findByRole('alertdialog')
    expect(confirm).toHaveTextContent('a escala volta a ser a versão 7')
    await user.click(within(confirm).getByRole('button', { name: 'Descartar alterações' }))
    expect(await screen.findByRole('listitem', { name: 'Demanda de Caixa' })).toBeInTheDocument()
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

  it('demanda: só as funções que o turno ainda não tem; alocar como extra', async () => {
    const user = await openEditor(MONDAY)
    await user.click(screen.getByRole('button', { name: 'Adicionar demanda' }))
    const dialog = await screen.findByRole('dialog', { name: 'Adicionar demanda' })
    // O almoço já tem atendente, auxiliar, caixa e cozinheiro: sobram bartender e pizzaiolo.
    expect(within(dialog).getAllByRole('option').map((o) => o.textContent)).toEqual(['Bartender', 'Pizzaiolo'])
    const quantity = within(dialog).getByLabelText(/Quantidade de pessoas/)
    await user.clear(quantity)
    await user.click(within(dialog).getByRole('button', { name: 'Adicionar demanda' }))
    expect(await within(dialog).findByText('Informe quantas pessoas.')).toBeInTheDocument()
    await user.type(quantity, '2')
    await user.click(within(dialog).getByRole('button', { name: 'Adicionar demanda' }))
    const demand = await screen.findByRole('listitem', { name: 'Demanda de Bartender' }, SLOW)

    await user.click(within(demand).getByRole('button', { name: /^Alocar em Bartender/ }))
    const assign = await screen.findByRole('dialog', { name: 'Alocar em Bartender' })
    await user.type(within(assign).getByLabelText('Buscar funcionário'), 'zzz')
    expect(within(assign).getByText('Ninguém encontrado com esse nome.')).toBeInTheDocument()
    await user.clear(within(assign).getByLabelText('Buscar funcionário'))
    await user.click(within(assign).getByRole('checkbox', { name: /Alocar como extra/ }))
    await user.click(within(assign).getByRole('button', { name: 'Alocar Diego Rocha' }))
    const chip = await screen.findByRole('button', { name: /^Diego Rocha, 4h/ }, SLOW)
    expect(within(chip).getByText('extra')).toBeInTheDocument()
  })
})

describe('ScheduleEditorPage — apoio', () => {
  it('visão de semana mostra os sete dias; a aba do dia fica na URL', async () => {
    const user = await openEditor('semana')
    for (let i = 0; i < 7; i++) expect(screen.getByRole('region', { name: formatDayLong(addDays(MONDAY, i)) })).toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: new RegExp(formatDayLong(THURSDAY).slice(0, 3), 'i') }))
    expect(await screen.findByRole('region', { name: formatDayLong(THURSDAY) })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: formatDayLong(MONDAY) })).not.toBeInTheDocument()
  })

  it('escalas anteriores: painel lateral de consulta', async () => {
    const user = await openEditor(MONDAY)
    await user.click(screen.getByRole('button', { name: 'Escalas anteriores' }))
    const sheet = await screen.findByRole('dialog', { name: 'Escalas anteriores' })
    expect(within(sheet).getAllByRole('option')).toHaveLength(3)
    expect((await within(sheet).findAllByText('Ana Souza')).length).toBeGreaterThan(0)
    await user.selectOptions(within(sheet).getByLabelText('Semana'), within(sheet).getAllByRole('option')[2] as HTMLElement)
    expect((await within(sheet).findAllByText('Bruno Lima')).length).toBeGreaterThan(0)
    expect(within(sheet).queryByRole('button', { name: /Alocar/ })).not.toBeInTheDocument() // só leitura
  })

  it('auto-preenchimento: revisa a proposta e aplica ao lote pendente', async () => {
    const user = await openEditor(MONDAY)
    await user.click(screen.getByRole('button', { name: 'Preencher automaticamente' }))
    const dialog = await screen.findByRole('dialog', { name: 'Preencher automaticamente' })
    expect(await within(dialog).findByRole('region', { name: 'Alocações propostas' })).toHaveTextContent('Alocações propostas (5)')
    expect(within(dialog).getByRole('region', { name: 'Vagas sem solução' })).toHaveTextContent('quem tem a função já está no limite de horas')
    expect(within(within(dialog).getByRole('region', { name: 'Distribuição de horas' })).getByRole('cell', { name: 'Henrique Alves' })).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: /Aplicar proposta/ }))
    expect(await pending('5 alterações pendentes (5 em alocações)')).toBeInTheDocument()
    // A proposta não introduz violação: dá para publicar direto.
    await waitFor(() => expect(publishButton()).toBeEnabled(), SLOW)

    // Com lote pendente, a proposta (calculada sobre a escala gravada) não é gerada.
    await user.click(screen.getByRole('button', { name: 'Preencher automaticamente' }))
    const again = await screen.findByRole('dialog', { name: 'Preencher automaticamente' })
    expect(within(again).getByText('Publique ou descarte as alterações pendentes primeiro')).toBeInTheDocument()
    expect(within(again).queryByRole('button', { name: /Aplicar proposta/ })).not.toBeInTheDocument()
    await user.click(within(again).getAllByRole('button', { name: 'Fechar' })[0] as HTMLElement)
  })

  it('sair com alterações pendentes pede confirmação (navegação interna e fechar a aba)', async () => {
    await prepare('manager')
    mountInDataRouter(<ScheduleEditorPage />, {
      route: route(CURRENT, MONDAY),
      path,
      extraRoutes: [{ path: '/u/:unitId/escalas/:scheduleId', element: <p>Tela da escala</p> }],
    })
    const user = userEvent.setup()
    await screen.findByRole('region', { name: 'Publicação' })
    const leave = () => new Event('beforeunload', { cancelable: true })
    const clean = leave()
    window.dispatchEvent(clean)
    expect(clean.defaultPrevented).toBe(false)

    await user.click(screen.getByRole('button', { name: 'Aumentar vagas de Caixa' }))
    expect(await pending('1 alteração pendente (1 em demanda)')).toBeInTheDocument()
    const dirty = leave()
    window.dispatchEvent(dirty)
    expect(dirty.defaultPrevented).toBe(true)

    await user.click(screen.getByRole('link', { name: /Ver a escala/ }))
    const dialog = await screen.findByRole('dialog', { name: 'Sair sem publicar?' })
    expect(dialog).toHaveTextContent('1 alteração pendente será perdida')
    await user.click(within(dialog).getByRole('button', { name: 'Continuar editando' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(screen.getByRole('region', { name: 'Publicação' })).toBeInTheDocument()

    await user.click(screen.getByRole('link', { name: /Ver a escala/ }))
    await user.click(within(await screen.findByRole('dialog', { name: 'Sair sem publicar?' })).getByRole('button', { name: 'Sair e descartar' }))
    expect(await screen.findByText('Tela da escala')).toBeInTheDocument()
  })

  it('sem alterações pendentes a navegação passa direto', async () => {
    await prepare('manager')
    mountInDataRouter(<ScheduleEditorPage />, {
      route: route(CURRENT, MONDAY),
      path,
      extraRoutes: [{ path: '/u/:unitId/escalas/:scheduleId', element: <p>Tela da escala</p> }],
    })
    await screen.findByRole('region', { name: 'Publicação' })
    await userEvent.setup().click(screen.getByRole('link', { name: /Ver a escala/ }))
    expect(await screen.findByText('Tela da escala')).toBeInTheDocument()
  })
})
