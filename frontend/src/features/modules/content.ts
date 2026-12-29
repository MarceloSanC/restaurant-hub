import type { ModuleId } from '@/shared/api/planned'
import type { Permission } from '@/entities/session'
import type { ModuleAvailability } from '@/entities/modules'

/**
 * Texto de produto de cada módulo — o que faz, o resultado de negócio, do que depende e
 * por onde entrar. Fonte: roadmap do backend (tabela de Steps e "Steps 9–13 — backlog") e
 * overview §3. O catálogo (`entities/modules`) traz rótulo, Step e as entregas previstas;
 * aqui fica só o que é próprio desta tela.
 */
export interface ModuleDependency {
  label: string
  reason: string
  /** Quando a dependência é outro módulo, a tela dele. */
  moduleId?: ModuleId
}

export interface ModuleLink {
  label: string
  description: string
  /** Rota da tela; recebe a unidade em foco quando a tela é por unidade. */
  to: (unitId: string) => string
  needsUnit: boolean
  permission: Permission
}

export interface ModuleDetails {
  /** O que o módulo faz, em linguagem do restaurante. */
  summary: string
  /** Resultado de negócio do Step (roadmap, "Tabela de Steps"). */
  businessResult: string
  /** Stages do backend que entregam o módulo; ausente = Step ainda não decomposto. */
  stages?: string
  /** Por que o Step ainda não foi decomposto (roadmap, "Steps 9–13"). */
  pendingReason?: string
  dependencies: ModuleDependency[]
  links: ModuleLink[]
}

export const AVAILABILITY_INFO: Record<ModuleAvailability, { tone: 'positive' | 'info' | 'neutral'; description: string }> = {
  live: {
    tone: 'positive',
    description: 'Backend entregue: as telas funcionam com os dados reais do restaurante.',
  },
  preview: {
    tone: 'info',
    description:
      'O contrato previsto já é conhecido e as telas existem. No modo de demonstração elas usam dados de exemplo; com o backend real ficam como “Recurso em desenvolvimento” até a Stage correspondente ser entregue.',
  },
  planned: {
    tone: 'neutral',
    description: 'O Step ainda não foi decomposto em Stages no backend: não há contrato nem tela, só o escopo combinado.',
  },
}

export const MODULE_DETAILS: Record<ModuleId, ModuleDetails> = {
  scheduling: {
    summary:
      'A escala da semana de cada unidade: por dia, os turnos em que a casa funciona e quantas pessoas de cada função cada turno pede. Quem monta aloca a equipe, vê os avisos na hora (sobreposição, descanso, tetos de horas, carga contratada) e publica — salvar é publicar. Quem tem login consulta a própria escala no celular.',
    businessResult:
      'O gerente monta, valida e publica a escala e o funcionário consulta; planilha e papel são aposentados. Com o auto-preenchimento (Step 5), a escala se monta sozinha respeitando as regras e a justiça distributiva, e o gerente só ajusta.',
    stages: 'Stages 4.1 → 4.8 (a API da escala é a 4.5) e Step 5 para o auto-preenchimento',
    dependencies: [
      {
        label: 'Equipe e funções cadastradas',
        reason: 'A demanda é declarada por função e as alocações usam os funcionários ativos da unidade (Step 3, já entregue).',
      },
    ],
    links: [
      {
        label: 'Escala',
        description: 'Dia, semana e mês com quem trabalha em cada turno; quem monta edita a semana ali mesmo.',
        to: (unitId) => `/u/${unitId}/escala`,
        needsUnit: true,
        permission: 'view_schedule',
      },
      {
        label: 'Minha escala',
        description: 'Os seus próximos turnos.',
        to: () => '/minha-escala',
        needsUnit: false,
        permission: 'view_own_schedule',
      },
      {
        label: 'Escala e validações',
        description: 'Início da semana, corte do dia e as regras que bloqueiam ou avisam.',
        to: () => '/configuracoes/escala',
        needsUnit: false,
        permission: 'view_schedule',
      },
    ],
  },
  timeclock: {
    summary:
      'Traz as marcações do relógio Control iD, pelo botão da tela, e compara com a escala publicada: para cada turno, o previsto, o realizado e o status — pontual, atraso, saída antecipada, falta, batida esquecida ou marcação fora da escala —, com tolerâncias configuráveis. É só relatório: sem alertas em tempo real e sem valores monetários.',
    businessResult: 'O previsto × realizado fica visível por funcionário e por dia, sem conferência manual.',
    stages: 'Stages 7.1 → 7.5',
    dependencies: [
      {
        label: 'Escala',
        reason: 'É a escala publicada que diz o que era previsto; sem ela não há com o que conciliar as marcações.',
        moduleId: 'scheduling',
      },
      {
        label: 'Relógio Control iD ligado ao RHiD',
        reason: 'O suporte do Restaurant Hub configura o relógio de cada unidade com a conta do RHiD do restaurante.',
      },
    ],
    links: [
      {
        label: 'Ponto',
        description: 'Previsto × realizado da unidade, semana a semana.',
        to: (unitId) => `/u/${unitId}/ponto`,
        needsUnit: true,
        permission: 'manage_attendance',
      },
      {
        label: 'Pessoas do relógio',
        description: 'Qual funcionário é cada pessoa cadastrada no relógio.',
        to: (unitId) => `/u/${unitId}/ponto/pessoas`,
        needsUnit: true,
        permission: 'manage_staff',
      },
      {
        label: 'Tolerâncias do ponto',
        description: 'Quantos minutos de atraso e de saída antecipada não contam.',
        to: () => '/configuracoes/ponto',
        needsUnit: false,
        permission: 'manage_tenant',
      },
    ],
  },
  hub: {
    summary:
      'Os painéis da direção sobre a escala: cobertura da demanda, horas contratadas × escaladas × cumpridas, horas sob demanda, período extra e pontualidade. Cada unidade tem a sua visão, e a Unidade Geral soma e compara as unidades: todas para o dono, as suas para o gerente.',
    businessResult:
      'Os diretores analisam a operação — cobertura, cumprimento e extras — por unidade e na Unidade Geral.',
    stages: 'Stages 8.1 → 8.2',
    dependencies: [
      {
        label: 'Escala',
        reason: 'Cobertura, horas escaladas, sob demanda e período extra saem da escala publicada.',
        moduleId: 'scheduling',
      },
      {
        label: 'Ponto',
        reason: 'Horas cumpridas e pontualidade saem do previsto × realizado.',
        moduleId: 'timeclock',
      },
    ],
    links: [
      {
        label: 'Hub de análise',
        description: 'Indicadores e gráficos por unidade e na Unidade Geral.',
        to: () => '/hub',
        needsUnit: false,
        permission: 'view_hub',
      },
    ],
  },
  inventory: {
    summary:
      'O estoque de insumos de cada unidade: o que chegou, o que se perdeu e o que há na prateleira, com quem lançou e quando. A compra entra pelo XML da nota do fornecedor. A venda do dia dá baixa pela ficha técnica, e cada insumo tem o saldo em que precisa ser reposto. A contagem pode ser feita no celular, um insumo por linha. O cadastro de produtos vendidos fica ao lado, com o mesmo código do caixa e a ficha técnica de cada um.',
    businessResult: 'O restaurante sabe quanto há de cada insumo, em cada unidade, e por que há essa quantidade.',
    stages: 'Stages 9.1 → 9.7',
    dependencies: [],
    links: [
      {
        label: 'Estoque',
        description: 'Saldo de cada insumo, entradas, perdas e histórico.',
        to: (unitId) => `/u/${unitId}/estoque`,
        needsUnit: true,
        permission: 'manage_stock',
      },
      {
        label: 'Contar estoque',
        description: 'Um insumo por linha, para contar com o celular na mão.',
        to: (unitId) => `/u/${unitId}/estoque/contagem`,
        needsUnit: true,
        permission: 'manage_stock',
      },
      {
        label: 'Baixa do dia',
        description: 'O que a venda de um dia tira do estoque, e o que ficou de fora.',
        to: (unitId) => `/u/${unitId}/estoque/baixa`,
        needsUnit: true,
        permission: 'manage_stock',
      },
      {
        label: 'Reposição',
        description: 'O que precisa ser comprado e o aviso por e-mail.',
        to: (unitId) => `/u/${unitId}/estoque/reposicao`,
        needsUnit: true,
        permission: 'manage_stock',
      },
      {
        label: 'Notas de compra',
        description: 'O XML do fornecedor vira entrada no estoque.',
        to: (unitId) => `/u/${unitId}/estoque/notas`,
        needsUnit: true,
        permission: 'manage_stock',
      },
      {
        label: 'Produtos',
        description: 'O que o restaurante vende, com grupo, código do caixa e ficha técnica.',
        to: () => '/produtos',
        needsUnit: false,
        permission: 'manage_products',
      },
    ],
  },
  pos: {
    summary:
      'A venda de cada dia, por produto, com o total do dia e do mês. Vem do Eyemobile, a pedido, ou de um arquivo no nosso modelo. Trazer um dia de novo substitui o que havia, e a tela avisa antes, com o total que está gravado.',
    businessResult: 'O dono e o gerente veem quanto cada unidade vendeu e quais dias ainda faltam.',
    stages: 'Stages 10.1 → 10.2',
    dependencies: [
      {
        label: 'Produtos com o código do caixa',
        reason: 'É pelo código que o vendido se liga ao produto cadastrado; o que não tem código aparece como “sem produto ligado”.',
      },
      {
        label: 'Chaves do Eyemobile, para sincronizar',
        reason: 'O suporte do Eyemobile as entrega ao restaurante; sem elas, a venda entra por arquivo.',
      },
    ],
    links: [
      {
        label: 'Vendas',
        description: 'Total de cada dia e do mês, com o que foi vendido.',
        to: (unitId) => `/u/${unitId}/vendas`,
        needsUnit: true,
        permission: 'manage_sales',
      },
      {
        label: 'Importar vendas',
        description: 'Subir a venda dos dias em um arquivo CSV.',
        to: (unitId) => `/u/${unitId}/vendas/importar`,
        needsUnit: true,
        permission: 'manage_sales',
      },
      {
        label: 'Ligação com o Eyemobile',
        description: 'Chaves do restaurante e a loja de cada unidade.',
        to: () => '/configuracoes/eyemobile',
        needsUnit: false,
        permission: 'manage_pos_connection',
      },
    ],
  },
  'table-orders': {
    summary:
      'As mesas de cada unidade: abrir o atendimento, lançar os pedidos pelo cardápio, ver a conta e encerrar. Cada pedido cai na fila da cozinha, que anda de recebido a entregue numa tela fixa ou no celular. Cada mesa tem um QR code para imprimir: com a mesa aberta pela equipe, o cliente vê o cardápio, pede e acompanha pelo próprio celular.',
    businessResult: 'O pedido chega à cozinha sem papel, e todo mundo vê a mesma conta da mesa.',
    stages: 'Stages 11.1 a 11.5 do backend',
    dependencies: [
      {
        label: 'Cardápio com preço',
        reason: 'Só entra no pedido o produto ativo que tem preço no cardápio.',
      },
      {
        label: 'Módulo ligado pelo dono',
        reason: 'Nasce desligado, porque ligar abre o pedido pelo QR code. O dono liga em Configurações → Módulos.',
      },
    ],
    links: [
      {
        label: 'Mesas',
        description: 'Quais estão ocupadas, o atendimento de cada uma e os QR codes.',
        to: (unitId) => `/u/${unitId}/mesas`,
        needsUnit: true,
        permission: 'operate_ordering',
      },
      {
        label: 'Cozinha',
        description: 'A fila de pedidos por entregar, que se atualiza sozinha.',
        to: (unitId) => `/u/${unitId}/cozinha`,
        needsUnit: true,
        permission: 'operate_ordering',
      },
      {
        label: 'Pedidos para o caixa',
        description: 'O pedido que devia ir sozinho para o caixa e não foi, com o que fazer em cada um.',
        to: (unitId) => `/u/${unitId}/mesas/caixa`,
        needsUnit: true,
        permission: 'operate_ordering',
      },
      {
        label: 'Cardápio da unidade',
        description: 'O que está à venda, para marcar o que esgotou.',
        to: (unitId) => `/u/${unitId}/cardapio`,
        needsUnit: true,
        permission: 'operate_menu',
      },
      {
        label: 'Editar o cardápio',
        description: 'Preço, descrição, ordem e o que aparece, em todas as unidades.',
        to: () => '/cardapio',
        needsUnit: false,
        permission: 'manage_products',
      },
    ],
  },
  delivery: {
    summary:
      'As entregas de cada unidade: digitar o pedido com endereço e valor a receber, montar a saída de um entregador na ordem das paradas e marcar o que houve em cada uma. O que não foi entregue pode ir em outra saída, com o motivo à vista. O entregador pode receber um link com as paradas dele.',
    businessResult: 'A equipe sabe o que está na rua, com quem, e quanto cada entregador tem a receber.',
    stages: 'Stages 12.2 a 12.4 do backend',
    dependencies: [],
    links: [
      {
        label: 'Entregas',
        description: 'As entregas e as saídas de cada dia.',
        to: (unitId) => `/u/${unitId}/entregas`,
        needsUnit: true,
        permission: 'manage_deliveries',
      },
      {
        label: 'Entregadores',
        description: 'Quem leva as entregas da unidade, com telefone.',
        to: (unitId) => `/u/${unitId}/entregas/entregadores`,
        needsUnit: true,
        permission: 'manage_deliveries',
      },
    ],
  },
}
