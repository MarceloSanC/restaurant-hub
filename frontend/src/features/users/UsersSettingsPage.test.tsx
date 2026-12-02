import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { UserSummary } from '@/shared/api/planned'
import { getTransport, setTransport, type TransportRequest, type TransportResponse } from '@/shared/api/transport'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { describeUnits, lockReason } from './access'
import { buildNewUserSchema, parseExtraUnitIds, resolveUnitIds } from './schemas'
import { UsersSettingsPage } from './UsersSettingsPage'

// `env` mutável: cada teste escolhe o modo (o mock real continua servindo as rotas REAIS).
const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'mock' as 'mock' | 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

beforeEach(() => {
  envState.env.apiMode = 'mock'
})

type User = ReturnType<typeof userEvent.setup>

const render = (as: TestAccount = 'owner') =>
  renderPage(<UsersSettingsPage />, { route: '/configuracoes/usuarios', path: '/configuracoes/usuarios', as })

const rowOf = (email: string) => screen.getByText(email).closest('tr') as HTMLElement

/** Troca a resposta de uma rota; com `passThrough`, a operação é gravada antes (500 do convite). */
function intercept(match: (request: TransportRequest) => boolean, response: TransportResponse, passThrough = false): void {
  const real = getTransport()
  setTransport(async (request) => {
    if (!match(request)) return real(request)
    if (passThrough) await real(request)
    return response
  })
}

async function openNewUser(user: User): Promise<HTMLElement> {
  await user.click(await screen.findByRole('button', { name: 'Novo usuário' }))
  return screen.findByRole('dialog')
}

const STRONG_PASSWORD = 'cavalo correto bateria'

describe('UsersSettingsPage (modo demonstração)', () => {
  it('lista usuários com papel, unidades pelo nome e situação', async () => {
    await render()
    await screen.findByText('gerente@bellavista.dev')
    expect(within(rowOf('gerente@bellavista.dev')).getByText('Gerente')).toBeInTheDocument()
    expect(within(rowOf('gerente@bellavista.dev')).getByText('Centro')).toBeInTheDocument()
    expect(within(rowOf('rh@bellavista.dev')).getByText('Centro, Shopping Norte')).toBeInTheDocument()
    expect(within(rowOf('dono@bellavista.dev')).getByText('Todas as unidades')).toBeInTheDocument()
    expect(within(rowOf('novo.gerente@bellavista.dev')).getByText('Convite pendente')).toBeInTheDocument()
    expect(within(rowOf('ana@bellavista.dev')).getByText('Ativo')).toBeInTheDocument()
    expect(screen.getByText(/prévia com dados de demonstração/i)).toBeInTheDocument()
  })

  it('não deixa o usuário alterar o próprio acesso', async () => {
    await render()
    await screen.findByText('dono@bellavista.dev')
    const own = rowOf('dono@bellavista.dev')
    expect(within(own).getByText('Você')).toBeInTheDocument()
    expect(within(own).getByText('Você não altera o próprio acesso')).toBeInTheDocument()
    expect(within(own).queryByRole('button')).not.toBeInTheDocument()
  })

  it('convida por e-mail (fluxo padrão) e a conta nasce pendente', async () => {
    await render()
    const user = userEvent.setup()
    const dialog = await openNewUser(user)
    expect(within(dialog).getByRole('radio', { name: /convidar por e-mail/i })).toBeChecked()
    expect(within(dialog).queryByLabelText(/^senha/i)).not.toBeInTheDocument()
    await user.type(within(dialog).getByLabelText(/^e-mail/i), 'Chefe@BellaVista.dev')
    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'manager')
    expect(within(dialog).getByText(/gerencia equipe, usuários e escala/i)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('checkbox', { name: 'Shopping Norte' }))
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))

    await screen.findByText('chefe@bellavista.dev')
    const row = rowOf('chefe@bellavista.dev')
    expect(within(row).getByText('Convite pendente')).toBeInTheDocument()
    expect(within(row).getByText('Shopping Norte')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('cria com senha de 12+ caracteres, sem regra de composição', async () => {
    await render()
    const user = userEvent.setup()
    const dialog = await openNewUser(user)
    await user.click(within(dialog).getByRole('radio', { name: /criar com senha/i }))
    expect(within(dialog).getByText(/você vai conhecer a senha desta pessoa/i)).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText(/^e-mail/i), 'rh2@bellavista.dev')
    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'hr')
    await user.click(within(dialog).getByRole('checkbox', { name: 'Centro' }))

    await user.type(within(dialog).getByLabelText(/^senha/i), 'curta123')
    await user.type(within(dialog).getByLabelText(/repita a senha/i), 'outra')
    await user.click(within(dialog).getByRole('button', { name: 'Criar usuário' }))
    expect(await within(dialog).findByText('A senha precisa ter pelo menos 12 caracteres.')).toBeInTheDocument()
    expect(within(dialog).getByText('As senhas não conferem.')).toBeInTheDocument()

    await user.clear(within(dialog).getByLabelText(/^senha/i))
    await user.type(within(dialog).getByLabelText(/^senha/i), STRONG_PASSWORD)
    await user.clear(within(dialog).getByLabelText(/repita a senha/i))
    await user.type(within(dialog).getByLabelText(/repita a senha/i), STRONG_PASSWORD)
    await user.click(within(dialog).getByRole('button', { name: 'Criar usuário' }))

    await screen.findByText('rh2@bellavista.dev')
    expect(within(rowOf('rh2@bellavista.dev')).getByText('Ativo')).toBeInTheDocument()
    expect(within(rowOf('rh2@bellavista.dev')).getByText('RH')).toBeInTheDocument()
  })

  it('exige papel escolhido e e-mail válido', async () => {
    await render()
    const user = userEvent.setup()
    const dialog = await openNewUser(user)
    await user.type(within(dialog).getByLabelText(/^e-mail/i), 'sem-arroba')
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    expect(await within(dialog).findByText('Escolha o papel.')).toBeInTheDocument()
    expect(within(dialog).getByText(/informe um e-mail válido/i)).toBeInTheDocument()
  })

  it('explica o 409 de e-mail já registrado (reenvio = esqueci minha senha)', async () => {
    await render()
    const user = userEvent.setup()
    const dialog = await openNewUser(user)
    await user.type(within(dialog).getByLabelText(/^e-mail/i), 'ana@bellavista.dev')
    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'employee')
    expect(within(dialog).getByText(/é alguém da equipe\?/i)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('checkbox', { name: 'Centro' }))
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    expect(await within(dialog).findByText(/este e-mail já tem conta/i)).toHaveTextContent(/esqueci minha senha/i)
  })

  it('avisa o dono quando um papel escopado ficaria sem unidade, e esconde unidades para o papel dono', async () => {
    await render()
    const user = userEvent.setup()
    const dialog = await openNewUser(user)
    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'manager')
    expect(within(dialog).getByText(/sem unidade, esta pessoa não enxerga nada/i)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('checkbox', { name: 'Centro' }))
    expect(within(dialog).queryByText(/sem unidade, esta pessoa não enxerga nada/i)).not.toBeInTheDocument()

    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'owner')
    expect(within(dialog).getByText(/dono enxerga todas as unidades/i)).toBeInTheDocument()
    expect(within(dialog).queryByRole('checkbox')).not.toBeInTheDocument()

    // Dono criado com unidade marcada antes: o corpo vai sem unidades.
    await user.type(within(dialog).getByLabelText(/^e-mail/i), 'socia@bellavista.dev')
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    await screen.findByText('socia@bellavista.dev')
    expect(within(rowOf('socia@bellavista.dev')).getByText('Todas as unidades')).toBeInTheDocument()
  })

  it('gerente só concede gerente/RH/funcionário, nas próprias unidades, e precisa marcar ao menos uma', async () => {
    await render('manager')
    const user = userEvent.setup()
    const dialog = await openNewUser(user)
    const roles = within(within(dialog).getByLabelText(/papel/i)).getAllByRole('option').map((o) => o.textContent)
    expect(roles).toEqual(['Selecione o papel', 'Gerente', 'RH', 'Funcionário'])
    expect(within(dialog).getAllByRole('checkbox')).toHaveLength(1)
    expect(within(dialog).getByRole('checkbox', { name: 'Centro' })).toBeInTheDocument()

    await user.type(within(dialog).getByLabelText(/^e-mail/i), 'novo@bellavista.dev')
    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'hr')
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    expect(await within(dialog).findByText(/escolha ao menos uma unidade/i)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('checkbox', { name: 'Centro' }))
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    await screen.findByText('novo@bellavista.dev')
  })

  it('RH oferece "Gerente" — cria gerente sem deter a edição de escala (issue #269 do backend)', async () => {
    await render('hr')
    const user = userEvent.setup()
    const dialog = await openNewUser(user)
    const roles = within(within(dialog).getByLabelText(/papel/i)).getAllByRole('option').map((o) => o.textContent)
    expect(roles).toEqual(['Selecione o papel', 'Gerente', 'RH', 'Funcionário'])
  })

  it('gerente não altera quem tem unidade fora do seu acesso', async () => {
    await render('manager')
    await screen.findByText('rh@bellavista.dev')
    expect(within(rowOf('rh@bellavista.dev')).getByText(/há unidades fora do seu acesso/i)).toBeInTheDocument()
    expect(within(rowOf('rh@bellavista.dev')).getByText('Centro, +1 fora do seu acesso')).toBeInTheDocument()
    expect(within(rowOf('ana@bellavista.dev')).getByRole('button', { name: /editar acesso/i })).toBeInTheDocument()
    expect(screen.queryByText('dono@bellavista.dev')).not.toBeInTheDocument()
  })

  it('avisa que a conta ficou pendente quando o e-mail do convite falha (500)', async () => {
    await render()
    const user = userEvent.setup()
    const dialog = await openNewUser(user)
    intercept(
      (request) => request.method === 'POST' && request.url.endsWith('/users/invitations'),
      { status: 500, body: { detail: 'erro interno', type: 'internal_error' } },
      true,
    )
    await user.type(within(dialog).getByLabelText(/^e-mail/i), 'chefe@bellavista.dev')
    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'manager')
    await user.click(within(dialog).getByRole('checkbox', { name: 'Centro' }))
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    expect(await within(dialog).findByText(/conta criada, mas o convite não foi enviado/i)).toBeInTheDocument()
    expect(within(dialog).getByText(/esqueci minha senha/i)).toBeInTheDocument()
    // A conta foi gravada: além do aviso no diálogo, ela aparece na lista (pendente).
    await waitFor(() => expect(screen.getAllByText('chefe@bellavista.dev')).toHaveLength(2))
  })

  it('traduz o 403 do servidor para a regra de concessão', async () => {
    await render()
    const user = userEvent.setup()
    const dialog = await openNewUser(user)
    intercept((request) => request.method === 'POST' && request.url.endsWith('/users/invitations'), {
      status: 403,
      body: { detail: 'acesso negado', type: 'forbidden' },
    })
    await user.type(within(dialog).getByLabelText(/^e-mail/i), 'chefe@bellavista.dev')
    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'manager')
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    expect(await within(dialog).findByText(/o servidor recusou o acesso pedido/i)).toBeInTheDocument()
  })

  it('edita papel e unidades de outro usuário', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Editar acesso de ana@bellavista.dev' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByRole('checkbox', { name: 'Centro' })).toBeChecked()
    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'hr')
    await user.click(within(dialog).getByRole('checkbox', { name: 'Shopping Norte' }))
    await user.click(within(dialog).getByRole('button', { name: 'Salvar acesso' }))
    await waitFor(() => expect(within(rowOf('ana@bellavista.dev')).getByText('RH')).toBeInTheDocument())
    expect(within(rowOf('ana@bellavista.dev')).getByText('Centro, Shopping Norte')).toBeInTheDocument()
  })

  it('desativa e reativa uma conta com confirmação', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Desativar ana@bellavista.dev' }))
    let confirm = await screen.findByRole('alertdialog')
    expect(within(confirm).getByText(/as sessões abertas são encerradas/i)).toBeInTheDocument()
    await user.click(within(confirm).getByRole('button', { name: 'Desativar conta' }))
    await waitFor(() => expect(within(rowOf('ana@bellavista.dev')).getByText('Desativado')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Reativar ana@bellavista.dev' }))
    confirm = await screen.findByRole('alertdialog')
    await user.click(within(confirm).getByRole('button', { name: 'Reativar conta' }))
    await waitFor(() => expect(within(rowOf('ana@bellavista.dev')).getByText('Ativo')).toBeInTheDocument())
  })

  it('nega o acesso a quem não gerencia usuários', async () => {
    await render('employee')
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Novo usuário' })).not.toBeInTheDocument()
  })
})

describe('UsersSettingsPage (modo live — sem listagem de usuários)', () => {
  beforeEach(() => {
    envState.env.apiMode = 'live'
  })

  it('mostra a listagem como em desenvolvimento e mantém o convite real', async () => {
    await render()
    const user = userEvent.setup()
    expect(await screen.findByText('Recurso em desenvolvimento')).toBeInTheDocument()
    expect(screen.getByText(/convidar e criar usuário funcionam normalmente/i)).toBeInTheDocument()
    expect(screen.queryByText(/prévia com dados de demonstração/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/^prévia/i)).not.toBeInTheDocument()

    const dialog = await openNewUser(user)
    // Sem `GET /me` não há unidades conhecidas: o id entra à mão.
    expect(within(dialog).getByText(/nenhuma unidade conhecida neste navegador/i)).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText(/^e-mail/i), 'chefe@bellavista.dev')
    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'manager')
    expect(within(dialog).getByText(/sem unidade, esta pessoa não enxerga nada/i)).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText(/outras unidades, pelo identificador/i), IDS.centro)
    expect(within(dialog).queryByText(/sem unidade, esta pessoa não enxerga nada/i)).not.toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))

    const created = (await screen.findByText('chefe@bellavista.dev')).closest('li') as HTMLElement
    expect(within(created).getByText(/gerente · 1 unidade/i)).toBeInTheDocument()
    expect(within(created).getByText('Convite enviado')).toBeInTheDocument()
  })

  it('gerente sem unidades conhecidas concede pelo identificador e recebe o 403 de unidade alheia', async () => {
    await render('manager')
    const user = userEvent.setup()
    const dialog = await openNewUser(user)
    await user.type(within(dialog).getByLabelText(/^e-mail/i), 'novo@bellavista.dev')
    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'employee')
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    expect(await within(dialog).findByText(/escolha ao menos uma unidade/i)).toBeInTheDocument()

    await user.type(within(dialog).getByLabelText(/outras unidades, pelo identificador/i), IDS.shopping)
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    expect(await within(dialog).findByText(/o servidor recusou o acesso pedido/i)).toBeInTheDocument()
  })
})

describe('regras de acesso (puras)', () => {
  const units = [{ id: 'u1', restaurant_id: 'r', name: 'Centro', timezone: 'America/Sao_Paulo' }]
  const target = (over: Partial<UserSummary>): UserSummary => ({
    id: 't',
    email: 't@x.com',
    role: 'employee',
    tenant_id: 'r',
    unit_ids: ['u1'],
    status: 'active',
    employee_ids: [],
    ...over,
  })

  it('resolve as unidades do corpo: dono sem unidade, união sem duplicatas', () => {
    expect(parseExtraUnitIds(' a, b\n\nc ; a ')).toEqual(['a', 'b', 'c', 'a'])
    expect(resolveUnitIds({ role: 'owner', unitIds: ['u1'], extraUnitIds: 'u2' })).toEqual([])
    expect(resolveUnitIds({ role: 'hr', unitIds: ['u1'], extraUnitIds: 'u2\nu1' })).toEqual(['u1', 'u2'])
  })

  it('recusa papel fora do que o ator concede e lista grande demais', () => {
    const schema = buildNewUserSchema('invite', 'manager', ['manager', 'hr', 'employee'])
    const base = { email: 'a@b.co', unitIds: ['u1'], extraUnitIds: '', password: '', confirm: '' }
    expect(schema.safeParse({ ...base, role: 'owner' }).success).toBe(false)
    expect(schema.safeParse({ ...base, role: 'hr' }).success).toBe(true)
    const many = Array.from({ length: 51 }, (_, i) => `u${i}`)
    expect(schema.safeParse({ ...base, role: 'hr', unitIds: many }).success).toBe(false)
    expect(schema.safeParse({ ...base, role: 'hr', extraUnitIds: 'x'.repeat(101) }).success).toBe(false)
  })

  it('descreve unidades e os motivos de bloqueio', () => {
    expect(describeUnits({ role: 'manager', unit_ids: [] }, units)).toBe('Nenhuma unidade')
    expect(describeUnits({ role: 'manager', unit_ids: ['u1', 'zz'] }, units)).toBe('Centro, +1 fora do seu acesso')
    expect(lockReason(target({ id: 'me' }), { id: 'me', role: 'owner' }, units)).toMatch(/próprio acesso/)
    expect(lockReason(target({ role: 'owner', unit_ids: [] }), { id: 'me', role: 'manager' }, units)).toMatch(/só o dono altera este papel/i)
    expect(lockReason(target({ unit_ids: ['u1', 'zz'] }), { id: 'me', role: 'hr' }, units)).toMatch(/fora do seu acesso/)
    expect(lockReason(target({ unit_ids: ['u1', 'zz'] }), { id: 'me', role: 'owner' }, units)).toBeNull()
  })
})
