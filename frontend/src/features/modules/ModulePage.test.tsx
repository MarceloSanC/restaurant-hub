import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { env } from '@/shared/config/env'
import { workspaceApi } from '@/entities/workspace'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { ModulePage } from './ModulePage'

const mutableEnv = env as { apiMode: 'live' | 'mock' }

const renderModule = (moduleId: string, as: TestAccount = 'owner', modules?: Record<string, boolean>) =>
  renderPage(<ModulePage />, { route: `/modulos/${moduleId}`, path: '/modulos/:moduleId', as, modules })

/** Os atalhos de tela ficam no cartão "Telas deste módulo"; espera a unidade em foco carregar. */
async function screens(): Promise<HTMLElement> {
  const title = await screen.findByRole('heading', { level: 2, name: 'Telas deste módulo' })
  const card = title.closest('section')
  if (!card) throw new Error('cartão de telas ausente')
  await waitFor(() => expect(card.querySelector('[aria-busy="true"]')).toBeNull())
  return card
}

const linkTargets = (card: HTMLElement) =>
  within(card)
    .getAllByRole('link')
    .map((link) => link.getAttribute('href'))

/** `GET /me` sem unidade: restaurante sem unidade ou login sem vínculo. */
function meWithoutUnits(role: 'owner' | 'hr') {
  vi.spyOn(workspaceApi, 'me').mockResolvedValue({
    user_id: role === 'owner' ? IDS.users.owner : IDS.users.hr,
    email: `${role}@bellavista.dev`,
    role,
    restaurant: { id: IDS.restaurant, name: 'Cantina Bella Vista' },
    units: [],
    impersonated_by: null,
  })
}

afterEach(() => {
  vi.restoreAllMocks()
  mutableEnv.apiMode = 'mock'
})

describe('ModulePage', () => {
  it('Escala: explica o módulo e leva às telas da unidade em foco', async () => {
    await renderModule('scheduling', 'manager')
    expect(screen.getByRole('heading', { level: 1, name: 'Escala' })).toBeInTheDocument()
    expect(screen.getByText('Step 4 do roteiro')).toBeInTheDocument()
    expect(screen.getByText(/planilha e papel são aposentados/)).toBeInTheDocument()
    expect(screen.getByText('Auto-preenchimento com justiça distributiva')).toBeInTheDocument()
    expect(screen.getByText(/Stages 4\.1 → 4\.8/)).toBeInTheDocument()
    expect(await screen.findByText('Sempre ativo: a escala é o núcleo do produto.')).toBeInTheDocument()
    expect(screen.getByText('Equipe e funções cadastradas')).toBeInTheDocument()
    // Módulo obrigatório não oferece ocultar.
    expect(screen.queryByRole('link', { name: /Configurações → Módulos/ })).not.toBeInTheDocument()
    expect(screen.queryByText('Ainda não decomposto no backend')).not.toBeInTheDocument()

    const card = await screens()
    expect(await within(card).findByText(/abrem em Centro, a unidade em foco/)).toBeInTheDocument()
    expect(linkTargets(card)).toEqual([
      `/u/${IDS.centro}/escala`,
      '/minha-escala',
      '/configuracoes/escala',
    ])
    expect(screen.getByRole('link', { name: 'Módulos' })).toHaveAttribute('href', '/modulos')
  })

  it('Ponto: depende da Escala e o dono chega às tolerâncias', async () => {
    await renderModule('timeclock', 'owner')
    expect(screen.getByRole('heading', { level: 1, name: 'Ponto' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Escala' })).toHaveAttribute('href', '/modulos/scheduling')
    expect(screen.getByText(/O suporte do Restaurant Hub configura o relógio de cada unidade/)).toBeInTheDocument()
    expect(await screen.findByText('Ligado: aparece no menu.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Desligar em Configurações → Módulos' })).toHaveAttribute('href', '/configuracoes/modulos')
    const card = await screens()
    await within(card).findByText(/abrem em Centro/)
    expect(linkTargets(card)).toEqual([`/u/${IDS.centro}/ponto`, `/u/${IDS.centro}/ponto/pessoas`, '/configuracoes/ponto'])
  })

  it('Ponto: o RH abre o relatório, mas não as tolerâncias', async () => {
    await renderModule('timeclock', 'hr')
    const card = await screens()
    await within(card).findByText(/abrem em Centro/)
    expect(linkTargets(card)).toEqual([`/u/${IDS.centro}/ponto`, `/u/${IDS.centro}/ponto/pessoas`])
    expect(screen.queryByRole('link', { name: /Configurações → Módulos/ })).not.toBeInTheDocument()
  })

  it('Ponto desligado pelo dono: diz que está desligado, não oferece as telas e o dono tem como ligar', async () => {
    await renderModule('timeclock', 'owner', { timeclock: false })
    expect(await screen.findByText('Desligado neste restaurante')).toBeInTheDocument()
    expect(screen.getByText(/as telas não abrem/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ligar em Configurações → Módulos' })).toHaveAttribute('href', '/configuracoes/modulos')
    const card = await screens()
    expect(within(card).getByText(/O módulo está desligado neste restaurante\. Ligue-o/)).toBeInTheDocument()
    expect(within(card).queryByRole('link')).not.toBeInTheDocument()
  })

  it('Ponto desligado, para quem não é dono: aponta quem liga', async () => {
    await renderModule('timeclock', 'hr', { timeclock: false })
    expect(within(await screens()).getByText(/Quem liga e desliga os módulos é o dono\./)).toBeInTheDocument()
  })

  it('Hub: consome Escala e Ponto; quem não tem acesso é avisado', async () => {
    await renderModule('hub', 'owner')
    expect(screen.getByRole('link', { name: 'Escala' })).toHaveAttribute('href', '/modulos/scheduling')
    expect(screen.getByRole('link', { name: 'Ponto' })).toHaveAttribute('href', '/modulos/timeclock')
    expect(linkTargets(await screens())).toEqual(['/hub'])
  })

  it('Hub para o RH: sem tela disponível para o papel', async () => {
    await renderModule('hub', 'hr')
    const card = await screens()
    expect(within(card).getByText('Seu papel não tem acesso às telas deste módulo.')).toBeInTheDocument()
    expect(within(card).queryByRole('link')).not.toBeInTheDocument()
  })

  it('funcionário na Escala só tem a própria escala', async () => {
    await renderModule('scheduling', 'employee')
    expect(linkTargets(await screens())).toEqual(['/minha-escala'])
  })

  it('Estoque: leva ao saldo, à contagem, à baixa, à reposição, às notas e aos produtos; só promete o que já funciona', async () => {
    await renderModule('inventory', 'manager')
    expect(screen.getByRole('heading', { level: 1, name: 'Estoque' })).toBeInTheDocument()
    expect(screen.getByText('Step 9 do roteiro')).toBeInTheDocument()
    expect(screen.getByText('Entrada, perda e contagem, com quem lançou e quando')).toBeInTheDocument()
    expect(screen.queryByText('Ainda não decomposto no backend')).not.toBeInTheDocument()
    const card = await screens()
    await within(card).findByText(/abrem em Centro/)
    expect(linkTargets(card)).toEqual([
      `/u/${IDS.centro}/estoque`,
      `/u/${IDS.centro}/estoque/contagem`,
      `/u/${IDS.centro}/estoque/baixa`,
      `/u/${IDS.centro}/estoque/reposicao`,
      `/u/${IDS.centro}/estoque/notas`,
      '/produtos',
    ])
  })

  it('Estoque para o RH: sem tela disponível para o papel', async () => {
    await renderModule('inventory', 'hr')
    const card = await screens()
    expect(within(card).getByText('Seu papel não tem acesso às telas deste módulo.')).toBeInTheDocument()
    expect(within(card).queryByRole('link')).not.toBeInTheDocument()
  })

  it('Pedidos em mesa para o funcionário: Mesas, Cozinha, Pedidos para o caixa e Cardápio da unidade', async () => {
    await renderModule('table-orders', 'employee')
    const card = await screens()
    expect(linkTargets(card)).toEqual([
      `/u/${IDS.centro}/mesas`,
      `/u/${IDS.centro}/cozinha`,
      `/u/${IDS.centro}/mesas/caixa`,
      `/u/${IDS.centro}/cardapio`,
    ])
  })

  it('Vendas: leva às telas da unidade; para o RH, nenhuma', async () => {
    const { unmount } = await renderModule('pos', 'manager')
    expect(screen.getByRole('heading', { level: 1, name: 'Vendas' })).toBeInTheDocument()
    expect(linkTargets(await screens())).toEqual([`/u/${IDS.centro}/vendas`, `/u/${IDS.centro}/vendas/importar`])
    unmount()
    const owner = await renderModule('pos', 'owner')
    expect(linkTargets(await screens())).toContain('/configuracoes/eyemobile')
    owner.unmount()
    await renderModule('pos', 'hr')
    expect(within(await screens()).getByText('Seu papel não tem acesso às telas deste módulo.')).toBeInTheDocument()
  })

  it('Delivery: leva às entregas e aos entregadores da unidade; para o funcionário, nenhuma', async () => {
    const { unmount } = await renderModule('delivery', 'manager')
    expect(screen.getByRole('heading', { level: 1, name: 'Delivery' })).toBeInTheDocument()
    expect(screen.getByText('Step 12 do roteiro')).toBeInTheDocument()
    expect(screen.getByText('Não depende de outro módulo do Restaurant Hub.')).toBeInTheDocument()
    expect(linkTargets(await screens())).toEqual([`/u/${IDS.centro}/entregas`, `/u/${IDS.centro}/entregas/entregadores`])
    unmount()
    await renderModule('delivery', 'employee')
    expect(within(await screens()).getByText('Seu papel não tem acesso às telas deste módulo.')).toBeInTheDocument()
  })

  it('id desconhecido: não encontrado, com volta para a lista', async () => {
    await renderModule('folha-de-pagamento')
    expect(screen.getByRole('heading', { level: 1, name: 'Módulo não encontrado' })).toBeInTheDocument()
    expect(screen.getByText('Este módulo não existe')).toBeInTheDocument()
    expect(screen.getByText(/“folha-de-pagamento”/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ver todos os módulos' })).toHaveAttribute('href', '/modulos')
  })

  it('admin da plataforma lê o roteiro sem selo de restaurante', async () => {
    await renderModule('timeclock', 'admin')
    expect(screen.getByRole('heading', { level: 1, name: 'Ponto' })).toBeInTheDocument()
    expect(screen.queryByText('Ativo neste restaurante')).not.toBeInTheDocument()
    expect(screen.queryByText('Neste restaurante')).not.toBeInTheDocument()
  })

  it('sem unidade em foco (GET /me sem unidades): avisa e mantém os atalhos que não dependem de unidade', async () => {
    meWithoutUnits('owner')
    await renderModule('scheduling', 'owner')
    const card = await screens()
    expect(await within(card).findByText('Nenhuma unidade em foco')).toBeInTheDocument()
    expect(within(card).getByText(/Cadastre a primeira unidade em Configurações → Unidades/)).toBeInTheDocument()
    expect(linkTargets(card)).toEqual(['/minha-escala', '/configuracoes/escala'])
  })

  it('sem unidade em foco para quem não é dono: pedir o vínculo', async () => {
    meWithoutUnits('hr')
    await renderModule('timeclock', 'hr')
    const card = await screens()
    expect(await within(card).findByText(/Peça ao dono do restaurante para vincular você/)).toBeInTheDocument()
    expect(within(card).queryByRole('link')).not.toBeInTheDocument()
  })
})
