import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi, type MockInstance } from 'vitest'
import { getTransport, setTransport } from '@/shared/api/transport'
import { toast } from '@/shared/ui/misc'
import { staffApi } from '@/entities/staff'
import { getServerDb, IDS, renderPage, type TestAccount } from '@/test/render'
import { EmployeeDetailPage } from './EmployeeDetailPage'

// `live` = backend real sem as rotas previstas (o cliente as recusa com `not_available`).
const envMock = vi.hoisted(() => ({
  apiBaseUrl: 'http://localhost:8000',
  apiMode: 'mock' as 'mock' | 'live',
  mockScenario: undefined as string | undefined,
}))
vi.mock('@/shared/config/env', () => ({ env: envMock }))

let toastSuccess: MockInstance

beforeEach(() => {
  toastSuccess = vi.spyOn(toast, 'success').mockImplementation(() => '')
})

afterEach(() => {
  envMock.apiMode = 'mock'
  toastSuccess.mockRestore()
})

/** Ids da semente piloto (`src/mocks/seed/pilot.ts`). */
const employeeId = (n: number) => `e0000000-0000-4000-8000-${String(n).padStart(12, '0')}`
const ANA = employeeId(1) // Centro, com login
const BRUNO = employeeId(2) // Centro, sem login, Cozinheiro, prefere tarde e noite
const ELAINE = employeeId(5) // Centro, com uma indisponibilidade de 2 dias
const KARINA = employeeId(11) // Centro, desligada
const LARISSA = employeeId(21) // Shopping Norte

const PATH = '/u/:unitId/equipe/:employeeId'

interface Options {
  as?: TestAccount
  unitId?: string
  tab?: 'indisponibilidades' | 'acesso' | 'acoes'
  scenario?: 'nominal' | 'empty'
}

function render(id: string, { as = 'manager', unitId = IDS.centro, tab, scenario }: Options = {}) {
  return renderPage(<EmployeeDetailPage />, {
    route: `/u/${unitId}/equipe/${id}${tab ? `?aba=${tab}` : ''}`,
    path: PATH,
    as,
    scenario,
    extraRoutes: [{ path: '/u/:unitId/equipe', element: <p>Lista da equipe</p> }],
  })
}

async function stored(id: string, unitId: string = IDS.centro) {
  const list = await staffApi.listEmployees(unitId, true)
  return list.find((item) => item.id === id)
}

const heading = (name: string) => screen.findByRole('heading', { level: 1, name })
const section = async (name: string) => within(await screen.findByRole('form', { name }))

describe('EmployeeDetailPage — ficha', () => {
  it('mostra nome, situação, jornada e unidade no cabeçalho', async () => {
    await render(BRUNO)
    expect(await heading('Bruno Lima')).toBeInTheDocument()
    expect(screen.getByText('Ativo')).toBeInTheDocument()
    expect(screen.getByText('Jornada fixa · 44 h/semana')).toBeInTheDocument()
    expect(await screen.findByText('Unidade Centro')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Equipe' })).toHaveAttribute('href', `/u/${IDS.centro}/equipe`)
    expect(screen.getByRole('tab', { name: 'Cadastro' })).toHaveAttribute('aria-selected', 'true')
  })

  it('troca de aba e guarda a aba na URL', async () => {
    await render(ELAINE)
    const user = userEvent.setup()
    await user.click(await screen.findByRole('tab', { name: /Indisponibilidades/ }))
    expect(await screen.findByRole('list', { name: 'Indisponibilidades' })).toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: 'Ações' }))
    expect(await screen.findByRole('button', { name: 'Desligar funcionário' })).toBeInTheDocument()
  })

  it('avisa quando o funcionário não existe nesta unidade', async () => {
    await render(employeeId(999))
    expect(await screen.findByText('Funcionário não encontrado nesta unidade')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Voltar para a equipe' })).toHaveAttribute('href', `/u/${IDS.centro}/equipe`)
  })

  it('trata funcionário de outra unidade como não encontrado aqui', async () => {
    await render(LARISSA, { as: 'owner' })
    expect(await screen.findByText('Funcionário não encontrado nesta unidade')).toBeInTheDocument()
  })

  it('mostra acesso negado ao funcionário', async () => {
    await render(BRUNO, { as: 'employee' })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(screen.queryByRole('tab')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Ações' })).not.toBeInTheDocument()
  })
})

describe('EmployeeDetailPage — aba Cadastro', () => {
  it('renomeia pelo endpoint de nome', async () => {
    await render(BRUNO)
    const user = userEvent.setup()
    const form = await section('Nome')
    expect(form.getByRole('button', { name: 'Salvar nome' })).toBeDisabled()
    const input = form.getByLabelText(/^nome/i)
    await user.clear(input)
    await user.type(input, 'Bruno Lima Jr')
    await user.click(form.getByRole('button', { name: 'Salvar nome' }))
    expect(await heading('Bruno Lima Jr')).toBeInTheDocument()
    expect(toastSuccess).toHaveBeenCalledWith('Nome atualizado para Bruno Lima Jr.')
    expect((await stored(BRUNO))?.name).toBe('Bruno Lima Jr')
    await waitFor(() => expect(form.getByRole('button', { name: 'Salvar nome' })).toBeDisabled())
  })

  it('recusa nome vazio no cliente', async () => {
    await render(BRUNO)
    const user = userEvent.setup()
    const form = await section('Nome')
    await user.clear(form.getByLabelText(/^nome/i))
    await user.type(form.getByLabelText(/^nome/i), '   ')
    await user.click(form.getByRole('button', { name: 'Salvar nome' }))
    expect(await form.findByText('O nome não pode ficar vazio.')).toBeInTheDocument()
    expect((await stored(BRUNO))?.name).toBe('Bruno Lima')
  })

  it('troca a jornada para sob demanda e de volta para fixa com vírgula', async () => {
    await render(BRUNO)
    const user = userEvent.setup()
    const form = await section('Jornada')
    expect(form.getByLabelText(/horas por semana/i)).toHaveValue('44')
    await user.click(form.getByRole('radio', { name: 'Sob demanda' }))
    expect(form.queryByLabelText(/horas por semana/i)).not.toBeInTheDocument()
    await user.click(form.getByRole('button', { name: 'Salvar jornada' }))
    await waitFor(() => expect(toastSuccess).toHaveBeenCalledWith('Jornada atualizada.'))
    expect((await stored(BRUNO))?.workload_profile).toEqual({ type: 'on_demand' })
    expect(screen.getAllByText('Sob demanda').length).toBeGreaterThan(1) // cabeçalho + opção

    await user.click(form.getByRole('radio', { name: 'Jornada fixa' }))
    await user.click(form.getByRole('button', { name: 'Salvar jornada' }))
    expect(await form.findByText('Informe as horas por semana (ex.: 44 ou 22,5).')).toBeInTheDocument()
    await user.type(form.getByLabelText(/horas por semana/i), '30,5')
    await user.click(form.getByRole('button', { name: 'Salvar jornada' }))
    expect(await screen.findByText('Jornada fixa · 30,5 h/semana')).toBeInTheDocument()
    expect((await stored(BRUNO))?.workload_profile).toEqual({ type: 'fixed', weekly_hours: '30.5' })
  })

  it('substitui o conjunto de funções e exige ao menos uma', async () => {
    await render(BRUNO)
    const user = userEvent.setup()
    const form = await section('Funções')
    const cozinheiro = await form.findByRole('checkbox', { name: 'Cozinheiro' })
    expect(cozinheiro).toBeChecked()
    await user.click(form.getByRole('checkbox', { name: 'Pizzaiolo' }))
    await user.click(form.getByRole('button', { name: 'Salvar funções' }))
    await waitFor(() => expect(toastSuccess).toHaveBeenCalledWith('Funções atualizadas.'))
    expect((await stored(BRUNO))?.job_function_ids).toHaveLength(2)

    await user.click(form.getByRole('checkbox', { name: 'Cozinheiro' }))
    await user.click(form.getByRole('checkbox', { name: 'Pizzaiolo' }))
    await user.click(form.getByRole('button', { name: 'Salvar funções' }))
    expect(await form.findByText('Escolha ao menos uma função.')).toBeInTheDocument()
    expect((await stored(BRUNO))?.job_function_ids).toHaveLength(2)
  })

  it('limpa a preferência de turno enviando null', async () => {
    await render(BRUNO)
    const user = userEvent.setup()
    const form = await section('Preferência de turno')
    expect(form.getByRole('checkbox', { name: 'Tarde' })).toBeChecked()
    expect(form.getByRole('checkbox', { name: 'Noite' })).toBeChecked()
    await user.click(form.getByRole('checkbox', { name: 'Tarde' }))
    await user.click(form.getByRole('checkbox', { name: 'Noite' }))
    await user.click(form.getByRole('button', { name: 'Salvar preferência' }))
    await waitFor(() => expect(toastSuccess).toHaveBeenCalledWith('Preferência de turno removida.'))
    expect((await stored(BRUNO))?.shift_preference).toBeNull()

    await user.click(form.getByRole('checkbox', { name: 'Madrugada' }))
    await user.click(form.getByRole('checkbox', { name: 'Manhã' }))
    await user.click(form.getByRole('button', { name: 'Salvar preferência' }))
    await waitFor(() => expect(toastSuccess).toHaveBeenCalledWith('Preferência de turno atualizada.'))
    expect((await stored(BRUNO))?.shift_preference).toEqual(['morning', 'overnight'])
  })

  it('funcionário desligado continua editável', async () => {
    await render(KARINA)
    const user = userEvent.setup()
    expect(await heading('Karina Duarte')).toBeInTheDocument()
    expect(screen.getByText('Funcionário desligado')).toBeInTheDocument()
    const form = await section('Nome')
    await user.type(form.getByLabelText(/^nome/i), ' Silva')
    await user.click(form.getByRole('button', { name: 'Salvar nome' }))
    expect(await heading('Karina Duarte Silva')).toBeInTheDocument()
    expect((await stored(KARINA))?.active).toBe(false)
  })

  it('mostra o erro do servidor dentro da seção', async () => {
    await render(BRUNO)
    const inner = getTransport()
    setTransport((request) =>
      request.method === 'PATCH'
        ? Promise.resolve({ status: 404, body: { detail: `funcionário não encontrado: '${BRUNO}'`, type: 'staff_error' } })
        : inner(request),
    )
    const user = userEvent.setup()
    const form = await section('Nome')
    await user.type(form.getByLabelText(/^nome/i), ' Jr')
    await user.click(form.getByRole('button', { name: 'Salvar nome' }))
    expect(await form.findByText(/não existe mais nesta unidade/i)).toBeInTheDocument()
  })
})

describe('EmployeeDetailPage — aba Indisponibilidades', () => {
  const START = () => screen.getByLabelText(/^início/i)
  const END = () => screen.getByLabelText(/^fim/i)

  async function addPeriod(user: ReturnType<typeof userEvent.setup>, start: string, end: string) {
    fireEvent.change(START(), { target: { value: start } })
    fireEvent.change(END(), { target: { value: end } })
    await user.click(screen.getByRole('button', { name: 'Adicionar período' }))
  }

  it('lista os períodos formatados, com a duração', async () => {
    await render(ELAINE, { tab: 'indisponibilidades' })
    const list = await screen.findByRole('list', { name: 'Indisponibilidades' })
    expect(within(list).getAllByRole('listitem')).toHaveLength(1)
    expect(within(list).getByText(/^\d{2}\/\d{2}\/\d{4} 00:00 até \d{2}\/\d{2}\/\d{4} 00:00$/)).toBeInTheDocument()
    expect(within(list).getByText('2 dias')).toBeInTheDocument()
    expect(within(screen.getByRole('tab', { name: /Indisponibilidades/ })).getByText('1')).toBeInTheDocument()
  })

  it('registra um período ingênuo, sem converter o horário', async () => {
    await render(BRUNO, { tab: 'indisponibilidades' })
    const user = userEvent.setup()
    expect(await screen.findByText('Nenhuma indisponibilidade registrada')).toBeInTheDocument()
    await addPeriod(user, '2030-01-10T08:00', '2030-01-12T18:30')
    expect(await screen.findByText('10/01/2030 08:00 até 12/01/2030 18:30')).toBeInTheDocument()
    expect(screen.getByText('58h30')).toBeInTheDocument()
    expect((await stored(BRUNO))?.unavailabilities).toEqual([{ start: '2030-01-10T08:00:00', end: '2030-01-12T18:30:00' }])
    expect(toastSuccess).toHaveBeenCalledWith('Indisponibilidade registrada.')
    expect(START()).toHaveValue('')
  })

  it('barra sobreposição no cliente e aceita período adjacente', async () => {
    await render(BRUNO, { tab: 'indisponibilidades' })
    const user = userEvent.setup()
    await screen.findByText('Nenhuma indisponibilidade registrada')
    await addPeriod(user, '2030-01-10T08:00', '2030-01-12T18:00')
    await screen.findByText('10/01/2030 08:00 até 12/01/2030 18:00')

    await addPeriod(user, '2030-01-11T00:00', '2030-01-13T00:00')
    expect(await screen.findByText(/se sobrepõe à indisponibilidade de 10\/01\/2030 08:00 até 12\/01\/2030 18:00/)).toBeInTheDocument()
    expect((await stored(BRUNO))?.unavailabilities).toHaveLength(1)

    await addPeriod(user, '2030-01-12T18:00', '2030-01-13T00:00')
    expect(await screen.findByText('12/01/2030 18:00 até 13/01/2030 00:00')).toBeInTheDocument()
    expect((await stored(BRUNO))?.unavailabilities).toHaveLength(2)
  })

  it('exige início antes do fim e os dois preenchidos', async () => {
    await render(BRUNO, { tab: 'indisponibilidades' })
    const user = userEvent.setup()
    await screen.findByText('Nenhuma indisponibilidade registrada')
    await user.click(screen.getByRole('button', { name: 'Adicionar período' }))
    expect(await screen.findByText('Informe o início.')).toBeInTheDocument()
    expect(screen.getByText('Informe o fim.')).toBeInTheDocument()
    await addPeriod(user, '2030-01-12T18:00', '2030-01-12T18:00')
    expect(await screen.findByText('O fim precisa ser depois do início.')).toBeInTheDocument()
    expect((await stored(BRUNO))?.unavailabilities).toEqual([])
  })

  it('mostra a mensagem do servidor quando ele recusa o período (422)', async () => {
    await render(BRUNO, { tab: 'indisponibilidades' })
    const inner = getTransport()
    setTransport((request) =>
      request.method === 'POST' && request.url.endsWith('/unavailabilities')
        ? Promise.resolve({
            status: 422,
            body: { detail: 'períodos de indisponibilidade não podem se sobrepor', type: 'staff_error' },
          })
        : inner(request),
    )
    const user = userEvent.setup()
    await screen.findByText('Nenhuma indisponibilidade registrada')
    await addPeriod(user, '2030-01-10T08:00', '2030-01-12T18:00')
    expect(await screen.findByText(/se sobrepõe a uma indisponibilidade já registrada/i)).toBeInTheDocument()
  })

  it('remove um período pela confirmação', async () => {
    await render(ELAINE, { tab: 'indisponibilidades' })
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /^Remover indisponibilidade de / }))
    const dialog = await screen.findByRole('alertdialog')
    await user.click(within(dialog).getByRole('button', { name: 'Remover indisponibilidade' }))
    expect(await screen.findByText('Nenhuma indisponibilidade registrada')).toBeInTheDocument()
    expect((await stored(ELAINE))?.unavailabilities).toEqual([])
    expect(toastSuccess).toHaveBeenCalledWith('Indisponibilidade removida.')
  })
})

describe('EmployeeDetailPage — aba Acesso', () => {
  it('envia o convite por e-mail e passa a mostrar o login vinculado', async () => {
    await render(BRUNO, { tab: 'acesso' })
    const user = userEvent.setup()
    const form = await section('Criar login')
    await user.type(form.getByLabelText(/^e-mail/i), 'Bruno@BellaVista.dev')
    expect(form.getByRole('radio', { name: 'Enviar convite por e-mail' })).toBeChecked()
    await user.click(form.getByRole('button', { name: 'Enviar convite' }))
    expect(await screen.findByText('Convite enviado para Bruno@BellaVista.dev')).toBeInTheDocument()
    expect(await screen.findByText('Vinculado')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.queryByRole('form', { name: 'Criar login' })).not.toBeInTheDocument()
    expect((await stored(BRUNO))?.user_id).toEqual(expect.any(String))
  })

  it('gera o link em mãos, mostra-o uma vez com aviso e copia', async () => {
    await render(BRUNO, { tab: 'acesso' })
    const user = userEvent.setup()
    const print = vi.spyOn(window, 'print').mockImplementation(() => {})
    const form = await section('Criar login')
    await user.type(form.getByLabelText(/^e-mail/i), 'bruno@bellavista.dev')
    await user.click(form.getByRole('radio', { name: 'Gerar link para entregar em mãos' }))
    await user.click(form.getByRole('button', { name: 'Gerar link' }))

    const dialog = await screen.findByRole('dialog', { name: 'Link de acesso gerado' })
    expect(within(dialog).getByText(/este link não aparece de novo/i)).toBeInTheDocument()
    expect(within(dialog).getByText(/gere outro em configurações/i)).toBeInTheDocument()
    const card = within(within(dialog).getByRole('region', { name: 'Cartão de acesso' }))
    const link = card.getByText(/\/definir-senha\?token=[0-9a-f]+$/).textContent
    expect(card.getByText('Bruno Lima')).toBeInTheDocument()
    expect(card.getByText('bruno@bellavista.dev')).toBeInTheDocument()
    expect(card.getByText(/7 dias \(168 horas\)/)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Copiar link' }))
    expect(await within(dialog).findByRole('button', { name: 'Link copiado' })).toBeInTheDocument()
    expect(await navigator.clipboard.readText()).toBe(link)
    await user.click(within(dialog).getByRole('button', { name: 'Imprimir cartão' }))
    expect(print).toHaveBeenCalledTimes(1)
    print.mockRestore()

    await user.click(within(dialog).getByRole('button', { name: 'Já entreguei, fechar' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(screen.queryByText(/definir-senha\?token=/)).not.toBeInTheDocument()
    expect(screen.getByText('Login criado para bruno@bellavista.dev')).toBeInTheDocument()
    expect(screen.getByText('Vinculado')).toBeInTheDocument()
  })

  it('se a cópia automática falhar, orienta a copiar à mão; Esc não fecha o link', async () => {
    await render(BRUNO, { tab: 'acesso' })
    const user = userEvent.setup()
    const toastError = vi.spyOn(toast, 'error').mockImplementation(() => '')
    const writeText = vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new Error('negado'))
    const form = await section('Criar login')
    await user.type(form.getByLabelText(/^e-mail/i), 'bruno@bellavista.dev')
    await user.click(form.getByRole('radio', { name: 'Gerar link para entregar em mãos' }))
    await user.click(form.getByRole('button', { name: 'Gerar link' }))
    const dialog = await screen.findByRole('dialog', { name: 'Link de acesso gerado' })

    await user.click(within(dialog).getByRole('button', { name: 'Copiar link' }))
    await waitFor(() => expect(toastError).toHaveBeenCalledWith(expect.stringMatching(/copie manualmente/i)))
    expect(within(dialog).getByRole('button', { name: 'Copiar link' })).toBeInTheDocument()
    await user.keyboard('{Escape}')
    expect(screen.getByRole('dialog', { name: 'Link de acesso gerado' })).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Fechar' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    writeText.mockRestore()
    toastError.mockRestore()
  })

  it('explica o 409 de e-mail que já é login de outra conta', async () => {
    await render(BRUNO, { tab: 'acesso' })
    const user = userEvent.setup()
    const form = await section('Criar login')
    await user.type(form.getByLabelText(/^e-mail/i), 'gerente@bellavista.dev')
    await user.click(form.getByRole('button', { name: 'Enviar convite' }))
    expect(await form.findByText(/já é o login de outra conta/i)).toBeInTheDocument()
    expect((await stored(BRUNO))?.user_id).toBeNull()
  })

  it('valida o e-mail no cliente', async () => {
    await render(BRUNO, { tab: 'acesso' })
    const user = userEvent.setup()
    const form = await section('Criar login')
    await user.type(form.getByLabelText(/^e-mail/i), 'sem-arroba')
    await user.click(form.getByRole('button', { name: 'Enviar convite' }))
    expect(await form.findByText(/informe um e-mail válido/i)).toBeInTheDocument()
  })

  it('no 500 de envio do convite, avisa que o login JÁ existe e aponta o "esqueci minha senha"', async () => {
    await render(BRUNO, { tab: 'acesso' })
    // O backend grava a conta e o vínculo ANTES de tentar o e-mail; a falha do envio vira 500.
    const inner = getTransport()
    setTransport(async (request) => {
      if (request.method !== 'POST' || !request.url.endsWith('/login')) return inner(request)
      await inner(request)
      return { status: 500, body: { detail: 'erro interno', type: 'internal_error' } }
    })
    const user = userEvent.setup()
    const form = await section('Criar login')
    await user.type(form.getByLabelText(/^e-mail/i), 'bruno@bellavista.dev')
    await user.click(form.getByRole('button', { name: 'Enviar convite' }))
    const notice = await screen.findByText('O login foi criado, mas o convite não foi enviado')
    expect(notice.closest('[role="note"]')).toHaveTextContent(/bruno@bellavista\.dev/)
    expect(notice.closest('[role="note"]')).toHaveTextContent(/esqueci minha senha/i)
    expect(await screen.findByText('Vinculado')).toBeInTheDocument()
    expect(screen.queryByRole('form', { name: 'Criar login' })).not.toBeInTheDocument()
  })

  it('no 500 sem nada gravado, mostra o erro e mantém o formulário', async () => {
    await render(BRUNO, { tab: 'acesso' })
    const inner = getTransport()
    setTransport((request) =>
      request.method === 'POST' && request.url.endsWith('/login')
        ? Promise.resolve({ status: 500, body: { detail: 'erro interno', type: 'internal_error' } })
        : inner(request),
    )
    const user = userEvent.setup()
    const form = await section('Criar login')
    await user.type(form.getByLabelText(/^e-mail/i), 'bruno@bellavista.dev')
    await user.click(form.getByRole('button', { name: 'Enviar convite' }))
    expect(await form.findByText(/o servidor encontrou um erro/i)).toBeInTheDocument()
    expect(screen.queryByText('O login foi criado, mas o convite não foi enviado')).not.toBeInTheDocument()
  })

  it('funcionário desligado não recebe login', async () => {
    await render(KARINA, { tab: 'acesso' })
    expect(await screen.findByText('Funcionário desligado não recebe login')).toBeInTheDocument()
    expect(screen.queryByRole('form', { name: 'Criar login' })).not.toBeInTheDocument()
  })

  it('vincula uma conta que já existe no restaurante (Stage 3.10)', async () => {
    await render(BRUNO, { tab: 'acesso' })
    const user = userEvent.setup()
    const form = await section('Vincular conta existente')
    await user.type(form.getByLabelText(/e-mail da conta/i), 'ninguem@bellavista.dev')
    await user.click(form.getByRole('button', { name: 'Vincular conta' }))
    expect(await form.findByText(/precisa ser deste restaurante e ter acesso a esta unidade/i)).toBeInTheDocument()

    await user.clear(form.getByLabelText(/e-mail da conta/i))
    await user.type(form.getByLabelText(/e-mail da conta/i), 'gerente@bellavista.dev')
    await user.click(form.getByRole('button', { name: 'Vincular conta' }))
    expect(await screen.findByText('Conta gerente@bellavista.dev vinculada')).toBeInTheDocument()
    expect((await stored(BRUNO))?.user_id).toBe(IDS.users.manager)
  })

  it('troca a conta vinculada por outra existente (Stage 3.10)', async () => {
    await render(ANA, { tab: 'acesso' })
    const user = userEvent.setup()
    const form = await section('Trocar a conta vinculada')
    await user.type(form.getByLabelText(/e-mail da nova conta/i), 'rh@bellavista.dev')
    await user.click(form.getByRole('button', { name: 'Trocar conta' }))
    expect(await screen.findByText('Login trocado para rh@bellavista.dev')).toBeInTheDocument()
    expect((await stored(ANA))?.user_id).toBe(IDS.users.hr)
  })

  it('desvincula o login de quem tem (Stage 3.10)', async () => {
    await render(ANA, { tab: 'acesso' })
    const user = userEvent.setup()
    expect(await screen.findByText('Vinculado')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Desvincular login' }))
    const dialog = await screen.findByRole('alertdialog')
    await user.click(within(dialog).getByRole('button', { name: 'Desvincular login' }))
    expect(await screen.findByText('Login desvinculado')).toBeInTheDocument()
    expect(await screen.findByRole('form', { name: 'Criar login' })).toBeInTheDocument()
    expect((await stored(ANA))?.user_id).toBeNull()
  })

  it('modo live: criar, vincular, trocar e desvincular aparecem sem selo de "em desenvolvimento"', async () => {
    envMock.apiMode = 'live'
    await render(BRUNO, { tab: 'acesso' })
    expect(await screen.findByRole('form', { name: 'Criar login' })).toBeInTheDocument()
    expect(screen.getByRole('form', { name: 'Vincular conta existente' })).toBeInTheDocument()
    expect(screen.queryByText('Recurso em desenvolvimento')).not.toBeInTheDocument()
  })
})

describe('EmployeeDetailPage — ciclo de vida', () => {
  it('desliga pela aba Ações e depois recontrata', async () => {
    await render(BRUNO, { tab: 'acoes' })
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Desligar funcionário' }))
    const dialog = await screen.findByRole('dialog', { name: 'Desligar Bruno Lima?' })
    expect(within(dialog).getByText(/continua no histórico/i)).toBeInTheDocument()
    expect(within(dialog).getByText(/não tem login, então nenhum acesso é afetado/i)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Desligar Bruno Lima' }))
    expect(await screen.findByText('Funcionário desligado')).toBeInTheDocument()
    expect(screen.getByText('Desligado')).toBeInTheDocument()
    expect(toastSuccess).toHaveBeenCalledWith('Você desligou Bruno Lima.')
    expect((await stored(BRUNO))?.active).toBe(false)

    await user.click(await screen.findByRole('button', { name: 'Recontratar funcionário' }))
    const rehire = await screen.findByRole('dialog', { name: 'Recontratar Bruno Lima?' })
    await user.click(within(rehire).getByRole('button', { name: 'Recontratar Bruno Lima' }))
    expect(await screen.findByText('Ativo')).toBeInTheDocument()
    expect(screen.queryByText('Funcionário desligado')).not.toBeInTheDocument()
    expect((await stored(BRUNO))?.active).toBe(true)
  })

  it('desliga pelo menu do cabeçalho e explica o efeito no login', async () => {
    await render(ANA)
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Ações' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Desligar' }))
    const dialog = await screen.findByRole('dialog', { name: 'Desligar Ana Souza?' })
    expect(within(dialog).getByText(/sessões abertas são encerradas/i)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Desligar Ana Souza' }))
    expect(await screen.findByText('Desligado')).toBeInTheDocument()
    expect((await stored(ANA))?.active).toBe(false)
  })

  it('recontrata um desligado pelo menu', async () => {
    await render(KARINA)
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Ações' }))
    expect(screen.queryByRole('menuitem', { name: 'Desligar' })).not.toBeInTheDocument()
    await user.click(await screen.findByRole('menuitem', { name: 'Recontratar' }))
    const dialog = await screen.findByRole('dialog', { name: 'Recontratar Karina Duarte?' })
    await user.click(within(dialog).getByRole('button', { name: 'Recontratar Karina Duarte' }))
    await waitFor(() => expect(toastSuccess).toHaveBeenCalledWith('Você recontratou Karina Duarte.'))
    expect((await stored(KARINA))?.active).toBe(true)
  })

  it('copia para outra unidade e oferece abrir a cópia', async () => {
    await render(BRUNO, { as: 'owner', tab: 'acoes' })
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Copiar para outra unidade' }))
    const dialog = await screen.findByRole('dialog', { name: 'Copiar Bruno Lima para outra unidade' })
    expect(within(dialog).getByText(/o login não é copiado/i)).toBeInTheDocument()
    const select = within(dialog).getByLabelText(/unidade de destino/i)
    expect(within(select).getAllByRole('option').map((option) => option.textContent)).toEqual(['Shopping Norte'])
    await user.click(within(dialog).getByRole('button', { name: 'Copiar funcionário' }))

    const done = await screen.findByRole('dialog', { name: 'Cópia criada' })
    expect(within(done).getByText(/os dois cadastros são independentes/i)).toBeInTheDocument()
    const copies = (await staffApi.listEmployees(IDS.shopping, true)).filter((item) => item.name === 'Bruno Lima')
    expect(copies).toHaveLength(1)
    expect(copies[0]).toMatchObject({ unit_id: IDS.shopping, user_id: null })
    expect(copies[0]?.id).not.toBe(BRUNO)

    await user.click(within(done).getByRole('link', { name: 'Abrir a cópia' }))
    expect(await screen.findByText('Unidade Shopping Norte')).toBeInTheDocument()
    expect(await heading('Bruno Lima')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('sem outra unidade visível, explica por que não dá para copiar', async () => {
    await render(BRUNO, { tab: 'acoes' })
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Copiar para outra unidade' }))
    const dialog = await screen.findByRole('dialog', { name: 'Copiar Bruno Lima para outra unidade' })
    expect(within(dialog).getByText('Nenhuma outra unidade disponível')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Copiar funcionário' })).toBeDisabled()
  })

  it('mostra o 403 da unidade de destino dentro do diálogo de cópia', async () => {
    await render(BRUNO, { as: 'owner', tab: 'acoes' })
    const inner = getTransport()
    setTransport((request) =>
      request.method === 'POST' && request.url.endsWith('/copies')
        ? Promise.resolve({ status: 403, body: { detail: 'acesso negado', type: 'forbidden' } })
        : inner(request),
    )
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Copiar para outra unidade' }))
    const dialog = await screen.findByRole('dialog', { name: 'Copiar Bruno Lima para outra unidade' })
    await user.click(within(dialog).getByRole('button', { name: 'Copiar funcionário' }))
    expect(await within(dialog).findByText(/não tem acesso à unidade de destino/i)).toBeInTheDocument()
  })

  it('apaga um cadastro que nem a escala nem o ponto citam e volta para a equipe', async () => {
    await render(BRUNO, { tab: 'acoes' })
    const db = getServerDb()
    db.schedules = []
    db.clockLinks = []
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Apagar cadastro' }))
    const dialog = await screen.findByRole('dialog', { name: 'Apagar o cadastro de Bruno Lima?' })
    expect(within(dialog).getByText(/cadastro criado por engano/i)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Apagar cadastro' }))
    expect(await screen.findByText('Lista da equipe')).toBeInTheDocument()
    expect(toastSuccess).toHaveBeenCalledWith('Cadastro de Bruno Lima apagado.')
  })

  it('explica o 409 ao apagar quem está numa escala: diz o motivo e a saída, sem id', async () => {
    await render(BRUNO, { tab: 'acoes' })
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Apagar cadastro' }))
    const dialog = await screen.findByRole('dialog', { name: 'Apagar o cadastro de Bruno Lima?' })
    await user.click(within(dialog).getByRole('button', { name: 'Apagar cadastro' }))
    const alert = await within(dialog).findByRole('alert')
    expect(alert).toHaveTextContent(/numa escala ou ligado ao relógio de ponto.*desligue em vez de apagar/i)
    expect(alert).not.toHaveTextContent(BRUNO)
    expect(await stored(BRUNO)).toBeDefined()
  })

  it('explica o 409 ao apagar cadastro com login: desligue em vez de apagar', async () => {
    await render(ANA)
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Ações' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Apagar cadastro' }))
    const dialog = await screen.findByRole('dialog', { name: 'Apagar o cadastro de Ana Souza?' })
    await user.click(within(dialog).getByRole('button', { name: 'Apagar cadastro' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/desligue em vez de apagar/i)
    expect(await stored(ANA)).toBeDefined()
    expect(screen.queryByText('Lista da equipe')).not.toBeInTheDocument()
  })
})
