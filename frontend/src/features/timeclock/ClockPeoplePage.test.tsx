import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { toast, Toaster } from '@/shared/ui/misc'
import { connectStoredSessionAuth, spyOnTransport } from '@/test/helpers'
import { getServerDb, IDS, renderPage, type TestAccount } from '@/test/render'
import { syncEveryClock } from '@/test/timeclock'
import { ClockPeoplePage } from './ClockPeoplePage'

const HENRIQUE = 'e0000000-0000-4000-8000-000000000008'
const PEOPLE = `/units/${IDS.centro}/clock-people`
const linkPath = (employeeId: string) => `/units/${IDS.centro}/employees/${employeeId}/clock-link`

/** Abre a tela com o relógio da unidade já lido: quem marcou o ponto aparece. */
function renderPeople(as: TestAccount = 'manager', prepare: () => void = () => {}) {
  return renderPage(
    <>
      <ClockPeoplePage />
      <Toaster theme="light" />
    </>,
    {
      route: `/u/${IDS.centro}/ponto/pessoas`,
      path: '/u/:unitId/ponto/pessoas',
      as,
      before: async () => {
        connectStoredSessionAuth()
        if (as !== 'employee') await syncEveryClock(IDS.centro)
        prepare()
      },
    },
  )
}

const rowOf = async (name: string) => within((await screen.findByText(name, { selector: 'li *' })).closest('li') as HTMLElement)
const refused = (status: number, code: string) => ({ status, body: { detail: 'detalhe técnico', type: 'timeclock_error', code } })

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 10, 19, 14, 0, 0) })
})

afterEach(() => {
  vi.useRealTimers()
  toast.getToasts().forEach((t) => toast.dismiss(t.id))
})

describe('ClockPeoplePage', () => {
  it('sugere o funcionário de mesmo nome e liga depois de a pessoa confirmar', async () => {
    const user = userEvent.setup()
    await renderPeople()
    const henrique = await rowOf('HENRIQUE ALVES')
    expect(henrique.getByText('Matrícula 108')).toBeInTheDocument()
    expect(henrique.getByLabelText(/Funcionário que é HENRIQUE ALVES/)).toHaveDisplayValue('Henrique Alves')
    expect(screen.getByText(/^1 pessoa do relógio sem funcionário/)).toBeInTheDocument()

    const spy = spyOnTransport()
    await user.click(henrique.getByRole('button', { name: 'Ligar HENRIQUE ALVES' }))
    expect(await screen.findByText('Ligação feita: HENRIQUE ALVES é Henrique Alves.')).toBeInTheDocument()
    expect(await screen.findByText('Todas as pessoas da lista já têm funcionário.')).toBeInTheDocument()
    expect(spy.to(linkPath(HENRIQUE), 'POST')).toHaveLength(1)
    // A lista muda sem voltar ao relógio, que leva até um minuto para responder.
    expect(spy.to(PEOPLE)).toHaveLength(0)
    spy.restore()
  })

  it('sem escolha, pede o funcionário; quem já está ligado não aparece entre as opções', async () => {
    const user = userEvent.setup()
    await renderPeople('manager', () => {
      const person = getServerDb().clockPeople.find((p) => p.name === 'HENRIQUE ALVES')
      if (person) person.name = 'H. ALVES'
    })
    const person = await rowOf('H. ALVES')
    const select = person.getByLabelText(/Funcionário que é/)
    expect(within(select).getAllByRole('option').map((o) => o.textContent)).toEqual(['Escolha…', 'Henrique Alves'])
    await user.click(person.getByRole('button', { name: 'Ligar H. ALVES' }))
    expect(person.getByText('Escolha o funcionário.')).toBeInTheDocument()
    expect(select).toHaveFocus()
  })

  it('desfaz a ligação com confirmação, e a pessoa volta para a fila', async () => {
    const user = userEvent.setup()
    await renderPeople('hr')
    await user.click((await rowOf('ANA SOUZA')).getByRole('button', { name: 'Desfazer a ligação de ANA SOUZA' }))
    const dialog = await screen.findByRole('alertdialog')
    expect(dialog).toHaveTextContent('As marcações deixam de contar para Ana Souza')
    await user.click(within(dialog).getByRole('button', { name: 'Desfazer ligação' }))
    expect(await screen.findByText('Ligação de ANA SOUZA desfeita.')).toBeInTheDocument()
    expect((await rowOf('ANA SOUZA')).getByRole('button', { name: 'Ligar ANA SOUZA' })).toBeInTheDocument()
  })

  it('só o dono inclui quem nunca marcou, e a ligação dele diz que é antes da primeira marcação', async () => {
    const user = userEvent.setup()
    await renderPeople('owner', () => {
      getServerDb().clockLinks = getServerDb().clockLinks.filter((l) => l.employee_id !== HENRIQUE)
    })
    await rowOf('HENRIQUE ALVES')
    expect(screen.queryByText('RAFAEL TORRES')).not.toBeInTheDocument()
    await user.click(screen.getByRole('switch', { name: 'Incluir quem nunca marcou o ponto nesta unidade' }))
    const rafael = await rowOf('RAFAEL TORRES')
    expect(rafael.getByText('Nunca marcou nesta unidade')).toBeInTheDocument()

    const spy = spyOnTransport()
    await user.selectOptions(rafael.getByLabelText(/Funcionário que é/), 'Henrique Alves')
    await user.click(rafael.getByRole('button', { name: 'Ligar RAFAEL TORRES' }))
    await screen.findByText('Ligação feita: RAFAEL TORRES é Henrique Alves.')
    expect(spy.to(linkPath(HENRIQUE), 'POST')[0]?.body).toMatchObject({ before_first_punch: true })
    spy.restore()
  })

  it('gerente e RH não veem a opção do dono', async () => {
    await renderPeople('manager')
    await rowOf('HENRIQUE ALVES')
    expect(screen.queryByRole('switch')).not.toBeInTheDocument()
  })

  it('recusa mostra o motivo na linha; se a lista estava velha, busca de novo', async () => {
    const user = userEvent.setup()
    await renderPeople()
    const henrique = await rowOf('HENRIQUE ALVES')
    const spy = spyOnTransport()
    spy.intercept((request) => (request.method === 'POST' ? refused(409, 'clock_person_already_linked') : undefined))
    await user.click(henrique.getByRole('button', { name: 'Ligar HENRIQUE ALVES' }))
    expect(await screen.findByText(/Outra pessoa acabou de ligar este cadastro/)).toBeInTheDocument()
    await waitFor(() => expect(spy.to(PEOPLE)).toHaveLength(1))

    spy.intercept((request) => (request.method === 'POST' ? refused(404, 'linked_employee_not_found') : undefined))
    await user.click((await rowOf('HENRIQUE ALVES')).getByRole('button', { name: 'Ligar HENRIQUE ALVES' }))
    expect(await screen.findByText(/não está mais ativo na unidade/)).toBeInTheDocument()
    expect(spy.to(PEOPLE)).toHaveLength(1)
    spy.restore()
  })

  it('relógio fora do ar: diz o que fazer e deixa tentar de novo, sem repetir sozinho', async () => {
    const user = userEvent.setup()
    let spy: ReturnType<typeof spyOnTransport> | undefined
    await renderPeople('manager', () => {
      spy = spyOnTransport()
      spy.intercept((request) => (request.url.includes('/clock-people') ? refused(503, 'time_record_source_unavailable') : undefined))
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('O relógio não respondeu')
    expect(spy?.to(PEOPLE)).toHaveLength(1)
    spy?.restore()
    await user.click(screen.getByRole('button', { name: 'Tentar de novo' }))
    expect(await screen.findByText('Já ligadas')).toBeInTheDocument()
  })

  it('avisa quem está no relógio sem CPF e explica a lista vazia', async () => {
    let spy: ReturnType<typeof spyOnTransport> | undefined
    await renderPeople('manager', () => {
      spy = spyOnTransport()
      spy.intercept((request) =>
        request.url.includes('/clock-people') ? { status: 200, body: { people: [], without_document: 2 } } : undefined,
      )
    })
    expect(await screen.findByText('2 pessoas estão no relógio sem CPF')).toBeInTheDocument()
    expect(screen.getByText('Ninguém do relógio para ligar')).toBeInTheDocument()
    spy?.restore()
  })

  it('funcionário não entra', async () => {
    await renderPeople('employee')
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})
