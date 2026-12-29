import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { Role, UserSummary } from '@/shared/api/schema'
import { getTransport, setTransport, type TransportRequest, type TransportResponse } from '@/shared/api/transport'
import { DESKTOP_QUERY } from '@/shared/lib/useMediaQuery'
import { renderPage, type TestAccount } from '@/test/render'
import { accessChange, canChangeStatus, canIssueSetupLink, describeUnits, lockReason } from './access'
import { buildNewUserSchema, resolveUnitIds } from './schemas'
import { UsersSettingsPage } from './UsersSettingsPage'

// Modo LIVE no arquivo inteiro: rota ainda marcada como prevista falharia aqui com "em
// desenvolvimento" (o cliente não chamaria o transporte); o mock com o contrato real responde.
const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

/** Computador (tabela) ou celular (cartões); o default de cada teste é o computador. */
function setDesktop(desktop: boolean): void {
  vi.mocked(window.matchMedia).mockImplementation(
    (query: string) => ({ matches: desktop && query === DESKTOP_QUERY, media: query, addEventListener: vi.fn(), removeEventListener: vi.fn() }) as unknown as MediaQueryList,
  )
}
beforeEach(() => setDesktop(true))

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

describe('UsersSettingsPage', () => {
  it('lista usuários com papel, unidades pelo nome e situação', async () => {
    await render()
    await screen.findByText('gerente@bellavista.dev')
    expect(within(rowOf('gerente@bellavista.dev')).getByText('Gerente')).toBeInTheDocument()
    expect(within(rowOf('gerente@bellavista.dev')).getByText('Centro')).toBeInTheDocument()
    expect(within(rowOf('rh@bellavista.dev')).getByText('Centro, Shopping Norte')).toBeInTheDocument()
    expect(within(rowOf('dono@bellavista.dev')).getByText('Todas as unidades')).toBeInTheDocument()
    expect(within(rowOf('novo.gerente@bellavista.dev')).getByText('Convite pendente')).toBeInTheDocument()
    expect(within(rowOf('ana@bellavista.dev')).getByText('Ativo')).toBeInTheDocument()
    expect(screen.queryByText(/prévia|em desenvolvimento/i)).not.toBeInTheDocument()
  })

  it('mostra o nome com o e-mail; sem nome, só o e-mail', async () => {
    await render()
    await screen.findByText('gerente@bellavista.dev')
    expect(within(rowOf('gerente@bellavista.dev')).getByText('Rafael Torres')).toBeInTheDocument()
    expect(within(rowOf('novo.gerente@bellavista.dev')).getAllByRole('cell')[0]?.textContent).toBe('novo.gerente@bellavista.dev')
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
    await user.type(within(dialog).getByLabelText(/^nome/i), ' Lia Reis ')
    await user.type(within(dialog).getByLabelText(/^e-mail/i), 'Chefe@BellaVista.dev')
    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'manager')
    expect(within(dialog).getByText(/gerencia equipe, usuários e escala/i)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('checkbox', { name: 'Shopping Norte' }))
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))

    await screen.findByText('chefe@bellavista.dev')
    const row = rowOf('chefe@bellavista.dev')
    expect(within(row).getByText('Lia Reis')).toBeInTheDocument()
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

  it('manda só o que mudou, e nada quando nada mudou', async () => {
    await render()
    const user = userEvent.setup()
    const bodies: unknown[] = []
    const real = getTransport()
    setTransport(async (request) => {
      if (request.method === 'PATCH') bodies.push(request.body)
      return real(request)
    })
    const openAna = async () => {
      await user.click(await screen.findByRole('button', { name: 'Editar acesso de ana@bellavista.dev' }))
      return screen.findByRole('dialog')
    }
    let dialog = await openAna()
    await user.click(within(dialog).getByRole('button', { name: 'Salvar acesso' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(bodies).toEqual([])

    dialog = await openAna()
    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'hr')
    await user.click(within(dialog).getByRole('button', { name: 'Salvar acesso' }))
    await waitFor(() => expect(within(rowOf('ana@bellavista.dev')).getByText('RH')).toBeInTheDocument())
    expect(bodies).toEqual([{ role: 'hr' }])
  })

  it('gerente edita outra pessoa das suas unidades só com os papéis que concede', async () => {
    await render('manager')
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Editar acesso de ana@bellavista.dev' }))
    const dialog = await screen.findByRole('dialog')
    const roles = within(within(dialog).getByLabelText(/papel/i)).getAllByRole('option').map((o) => o.textContent)
    expect(roles).toEqual(['Selecione o papel', 'Gerente', 'RH', 'Funcionário'])
    expect(within(dialog).getAllByRole('checkbox')).toHaveLength(1)
    await user.click(within(dialog).getByRole('checkbox', { name: 'Centro' }))
    await user.click(within(dialog).getByRole('button', { name: 'Salvar acesso' }))
    expect(await within(dialog).findByText(/escolha ao menos uma unidade/i)).toBeInTheDocument()
  })

  it('explica a recusa do último dono (409) e a de concessão (403) dentro do diálogo', async () => {
    await render()
    const user = userEvent.setup()
    const inviteDialog = await openNewUser(user)
    await user.type(within(inviteDialog).getByLabelText(/^e-mail/i), 'socia@bellavista.dev')
    await user.selectOptions(within(inviteDialog).getByLabelText(/papel/i), 'owner')
    await user.click(within(inviteDialog).getByRole('button', { name: 'Enviar convite' }))
    await user.click(await screen.findByRole('button', { name: 'Editar acesso de socia@bellavista.dev' }))
    const dialog = await screen.findByRole('dialog', { name: 'Editar acesso' })
    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'hr')

    let refusal: TransportResponse = { status: 409, body: { detail: 'o restaurante ficaria sem dono com conta ativa', type: 'identity_error' } }
    const real = getTransport()
    setTransport(async (request) => (request.method === 'PATCH' ? refusal : real(request)))
    await user.click(within(dialog).getByRole('button', { name: 'Salvar acesso' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/único dono com conta ativa.*convide outro dono/i)
    refusal = { status: 403, body: { detail: 'acesso negado', type: 'forbidden' } }
    await user.click(within(dialog).getByRole('button', { name: 'Salvar acesso' }))
    await waitFor(() => expect(within(dialog).getByRole('alert')).toHaveTextContent(/papéis que detém, nas unidades em que atua/i))
  })

  it('no celular vira lista de cartões, com a mesma ação e o mesmo bloqueio', async () => {
    setDesktop(false)
    await render('manager')
    const card = (await screen.findByText('ana@bellavista.dev')).closest('li') as HTMLElement
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    expect(within(card).getByText('Funcionário · Centro')).toBeInTheDocument()
    expect(within(card).getByRole('button', { name: 'Editar acesso de ana@bellavista.dev' })).toBeInTheDocument()
    const own = screen.getByText('gerente@bellavista.dev').closest('li') as HTMLElement
    expect(within(own).getByText('Você não altera o próprio acesso')).toBeInTheDocument()
    expect(within(own).queryByRole('button')).not.toBeInTheDocument()
  })

  it('dono desativa e reativa uma conta, com confirmação, e a lista mostra a situação', async () => {
    await render()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Desativar conta de ana@bellavista.dev' }))
    const confirm = await screen.findByRole('alertdialog', { name: 'Desativar a conta de ana@bellavista.dev?' })
    expect(confirm).toHaveTextContent(/sai do sistema na hora.*cadastro em Equipe e os turnos dela não mudam/)
    await user.click(within(confirm).getByRole('button', { name: 'Desativar conta' }))
    await waitFor(() => expect(within(rowOf('ana@bellavista.dev')).getByText('Desativado')).toBeInTheDocument())
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()

    await user.click(within(rowOf('ana@bellavista.dev')).getByRole('button', { name: 'Reativar conta de ana@bellavista.dev' }))
    await user.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Reativar conta' }))
    await waitFor(() => expect(within(rowOf('ana@bellavista.dev')).getByText('Ativo')).toBeInTheDocument())
  })

  it('RH desativa gerente e funcionário; gerente não desativa ninguém', async () => {
    const offered = () => screen.queryAllByRole('button', { name: /^Desativar conta de/ }).map((b) => b.getAttribute('aria-label'))
    const { unmount } = await render('hr')
    await screen.findByText('ana@bellavista.dev')
    expect(offered()).toEqual(expect.arrayContaining(['Desativar conta de ana@bellavista.dev', 'Desativar conta de gerente@bellavista.dev']))
    expect(offered()).not.toContain('Desativar conta de rh@bellavista.dev')
    unmount()
    await render('manager')
    await screen.findByText('ana@bellavista.dev')
    expect(offered()).toEqual([])
  })

  it('explica a recusa de desativar o último dono (409) e a conta fora do alcance (403) no diálogo', async () => {
    await render()
    const user = userEvent.setup()
    const invite = await openNewUser(user)
    await user.type(within(invite).getByLabelText(/^e-mail/i), 'socia@bellavista.dev')
    await user.selectOptions(within(invite).getByLabelText(/papel/i), 'owner')
    await user.click(within(invite).getByRole('button', { name: 'Enviar convite' }))
    let refusal: TransportResponse = { status: 409, body: { detail: 'o restaurante ficaria sem dono com conta ativa', type: 'identity_error' } }
    await user.click(await screen.findByRole('button', { name: 'Desativar conta de socia@bellavista.dev' }))
    const real = getTransport()
    setTransport(async (request) => (request.url.endsWith('/deactivation') ? refusal : real(request)))
    const confirm = await screen.findByRole('alertdialog')
    await user.click(within(confirm).getByRole('button', { name: 'Desativar conta' }))
    expect(await within(confirm).findByRole('alert')).toHaveTextContent(/único dono com conta ativa/)
    refusal = { status: 403, body: { detail: 'acesso negado', type: 'forbidden' } }
    await user.click(within(confirm).getByRole('button', { name: 'Desativar conta' }))
    await waitFor(() => expect(within(confirm).getByRole('alert')).toHaveTextContent(/fora do seu alcance/))
  })

  it('gera um link novo para quem ainda não tem senha, e mostra-o uma vez', async () => {
    await render()
    const user = userEvent.setup()
    await screen.findByText('novo.gerente@bellavista.dev')
    expect(screen.getAllByRole('button', { name: /^gerar novo link/i })).toHaveLength(1)
    await user.click(screen.getByRole('button', { name: 'Gerar novo link para novo.gerente@bellavista.dev' }))
    const confirmation = await screen.findByRole('alertdialog')
    expect(confirmation).toHaveTextContent(/já tinha para de valer/i)
    await user.click(within(confirmation).getByRole('button', { name: 'Gerar novo link' }))

    const dialog = await screen.findByRole('dialog', { name: 'Link de acesso gerado' })
    // O que faz a impressão sair só com o cartão (index.css).
    expect(dialog).toHaveAttribute('data-print-only')
    expect(within(dialog).getByText(/\/definir-senha\?token=[0-9a-f]+$/)).toBeInTheDocument()
    expect(within(dialog).getByText('novo.gerente@bellavista.dev')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument())
    await user.click(within(dialog).getByRole('button', { name: 'Já entreguei, fechar' }))
    await waitFor(() => expect(screen.queryByText(/definir-senha/)).not.toBeInTheDocument())
  })

  it('explica no diálogo quando a conta já definiu a senha (409) ou saiu do alcance (403)', async () => {
    await render()
    const user = userEvent.setup()
    const isReissue = (request: TransportRequest) => request.url.endsWith('/setup-link')
    await user.click(await screen.findByRole('button', { name: 'Gerar novo link para novo.gerente@bellavista.dev' }))
    const dialog = await screen.findByRole('alertdialog')
    intercept(isReissue, { status: 409, body: { detail: 'a conta não está à espera de definir a senha', type: 'identity_error' } })
    await user.click(within(dialog).getByRole('button', { name: 'Gerar novo link' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/já definiu a senha ou foi desativada/i)
    intercept(isReissue, { status: 403, body: { detail: 'acesso negado', type: 'forbidden' } })
    await user.click(within(dialog).getByRole('button', { name: 'Gerar novo link' }))
    await waitFor(() => expect(within(dialog).getByRole('alert')).toHaveTextContent(/fora do seu alcance/i))
  })

  it('mostra o erro da listagem com a opção de tentar de novo', async () => {
    await render()
    await screen.findByText('ana@bellavista.dev')
    const user = userEvent.setup()
    const real = getTransport()
    setTransport(async (request) => (request.method === 'GET' && request.url.endsWith('/users') ? { status: 500, body: null } : real(request)))
    const dialog = await openNewUser(user)
    await user.type(within(dialog).getByLabelText(/^e-mail/i), 'nova@bellavista.dev')
    await user.selectOptions(within(dialog).getByLabelText(/papel/i), 'owner')
    await user.click(within(dialog).getByRole('button', { name: 'Enviar convite' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(await screen.findByRole('button', { name: 'Tentar novamente' })).toBeInTheDocument()
    setTransport(real)
    await user.click(screen.getByRole('button', { name: 'Tentar novamente' }))
    expect(await screen.findByText('nova@bellavista.dev')).toBeInTheDocument()
  })

  it('nega o acesso a quem não gerencia usuários', async () => {
    await render('employee')
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Novo usuário' })).not.toBeInTheDocument()
  })
})

describe('regras de acesso (puras)', () => {
  const units = [{ id: 'u1', name: 'Centro', timezone: 'America/Sao_Paulo' }]
  const target = (over: Partial<UserSummary>): UserSummary => ({
    id: 't',
    email: 't@x.com',
    role: 'employee',
    tenant_id: 'r',
    unit_ids: ['u1'],
    status: 'active',
    ...over,
  })

  it('resolve as unidades do corpo: dono sem unidade, sem duplicatas', () => {
    expect(resolveUnitIds({ role: 'owner', unitIds: ['u1'] })).toEqual([])
    expect(resolveUnitIds({ role: 'hr', unitIds: ['u1', 'u2', 'u1'] })).toEqual(['u1', 'u2'])
  })

  it('recusa papel fora do que o ator concede e lista grande demais', () => {
    const schema = buildNewUserSchema('invite', 'manager', ['manager', 'hr', 'employee'])
    const base = { name: '', email: 'a@b.co', unitIds: ['u1'], password: '', confirm: '' }
    expect(schema.safeParse({ ...base, role: 'owner' }).success).toBe(false)
    expect(schema.safeParse({ ...base, role: 'hr' }).success).toBe(true)
    const many = Array.from({ length: 51 }, (_, i) => `u${i}`)
    expect(schema.safeParse({ ...base, role: 'hr', unitIds: many }).success).toBe(false)
  })

  it('descreve unidades e os motivos de bloqueio', () => {
    expect(describeUnits({ role: 'manager', unit_ids: [] }, units)).toBe('Nenhuma unidade')
    expect(describeUnits({ role: 'manager', unit_ids: ['u1', 'zz'] }, units)).toBe('Centro, +1 fora do seu acesso')
    expect(lockReason(target({ id: 'me' }), { id: 'me', role: 'owner' }, units)).toMatch(/próprio acesso/)
    expect(lockReason(target({ role: 'owner', unit_ids: [] }), { id: 'me', role: 'manager' }, units)).toMatch(/só o dono altera este papel/i)
    expect(lockReason(target({ unit_ids: ['u1', 'zz'] }), { id: 'me', role: 'hr' }, units)).toMatch(/fora do seu acesso/)
    expect(lockReason(target({ unit_ids: ['u1', 'zz'] }), { id: 'me', role: 'owner' }, units)).toBeNull()
    expect(lockReason(target({ unit_ids: [] }), { id: 'me', role: 'manager' }, units)).toMatch(/não tem unidade/)
    expect(lockReason(target({ unit_ids: [] }), { id: 'me', role: 'owner' }, units)).toBeNull()
  })

  it('desativar: alcance por papel e, fora o dono, só contas inteiras nas próprias unidades', () => {
    const by = (role: Role, over: Partial<UserSummary>) => canChangeStatus(target(over), { id: 'me', role }, units)
    expect(by('owner', { role: 'owner', unit_ids: [] })).toBe(true)
    expect(by('owner', { id: 'me', role: 'owner' })).toBe(false)
    expect(by('hr', { role: 'manager' })).toBe(true)
    expect(by('hr', { role: 'hr' })).toBe(false)
    expect(by('hr', { unit_ids: ['u1', 'zz'] })).toBe(false)
    expect(by('hr', { unit_ids: [] })).toBe(false)
    expect(by('manager', {})).toBe(false)
  })

  it('link novo: só conta sem senha, ao alcance de quem a criaria, e nunca o de um dono para o admin', () => {
    const by = (role: Role, over: Partial<UserSummary>, impersonating = false) =>
      canIssueSetupLink(target({ status: 'pending', ...over }), { id: 'me', role, impersonating }, units)
    expect(by('owner', { role: 'owner', unit_ids: [] })).toBe(true)
    expect(by('owner', { role: 'owner', unit_ids: [] }, true)).toBe(false)
    expect(by('owner', { role: 'manager' }, true)).toBe(true)
    expect(by('owner', { status: 'active' })).toBe(false)
    expect(by('owner', { status: 'disabled' })).toBe(false)
    expect(by('manager', { role: 'employee' })).toBe(true)
    expect(by('manager', { role: 'owner' })).toBe(false)
    expect(by('hr', { unit_ids: [] })).toBe(false)
  })

  it('o corpo da edição leva só o que mudou (a ordem das unidades não conta)', () => {
    const user = target({ role: 'manager', unit_ids: ['u1', 'u2'] })
    expect(accessChange(user, { role: 'manager', unitIds: ['u2', 'u1'] })).toBeNull()
    expect(accessChange(user, { role: 'hr', unitIds: ['u1', 'u2'] })).toEqual({ role: 'hr' })
    expect(accessChange(user, { role: 'manager', unitIds: ['u1', 'u3'] })).toEqual({ unit_ids: ['u1', 'u3'] })
    expect(accessChange(user, { role: 'owner', unitIds: [] })).toEqual({ role: 'owner', unit_ids: [] })
  })
})
