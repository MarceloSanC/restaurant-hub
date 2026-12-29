import {
  BarChart3,
  CalendarClock,
  CreditCard,
  Fingerprint,
  Package,
  Receipt,
  Truck,
  UtensilsCrossed,
  type LucideIcon,
} from 'lucide-react'
import type { ModuleId } from '@/shared/api/planned'

/**
 * Módulos do produto — um por Step de negócio do roadmap (overview §3). O catálogo é
 * estático; o que muda por restaurante é QUAIS aparecem (preferência em `preferences.ts`).
 *
 * `availability`:
 *  - `live`     — backend entregue (telas funcionam no modo live);
 *  - `preview`  — contrato previsto conhecido; telas completas no modo mock;
 *  - `planned`  — Step ainda sem decomposição no backend; a tela descreve o escopo.
 */
export type ModuleAvailability = 'live' | 'preview' | 'planned'

export interface ProductModule {
  id: ModuleId
  label: string
  description: string
  icon: LucideIcon
  /** Step do roadmap do backend. */
  step: number
  availability: ModuleAvailability
  /** Pode ser escondido pelo dono? (escala é o núcleo do produto). */
  optional: boolean
  /** Entregas previstas — vira a lista "o que vem aí" da tela do módulo. */
  capabilities: string[]
}

export const MODULES: readonly ProductModule[] = [
  {
    id: 'scheduling',
    label: 'Escala',
    description: 'Monte, valide e publique a escala da semana; a equipe consulta a própria escala.',
    icon: CalendarClock,
    step: 4,
    // Montar, publicar e consultar são reais desde a Stage 4.5, a configuração desde a 4.8, o
    // e-mail da publicação desde a 4.6 e o auto-preenchimento desde a 5.2.
    availability: 'live',
    optional: false,
    capabilities: [
      'Turnos e demanda por função',
      'Validações configuráveis (bloquear ou avisar)',
      'Publicação com aviso por e-mail',
      'Auto-preenchimento com justiça distributiva',
    ],
  },
  {
    id: 'timeclock',
    label: 'Ponto',
    description: 'Marcações do Control iD e previsto × realizado sem conferência manual.',
    icon: Fingerprint,
    step: 7,
    availability: 'preview',
    optional: true,
    capabilities: ['Sincronização com o Control iD Cloud', 'Atrasos, faltas e extras', 'Tolerâncias configuráveis'],
  },
  {
    id: 'hub',
    label: 'Hub de análise',
    description: 'Painéis para a direção: cobertura, horas e uso de extras, por unidade e na Unidade Geral.',
    icon: BarChart3,
    step: 8,
    availability: 'preview',
    optional: true,
    capabilities: ['Cobertura da demanda', 'Horas contratadas × escaladas × cumpridas', 'Comparativo entre unidades'],
  },
  {
    id: 'inventory',
    label: 'Estoque',
    description: 'Quanto há de cada insumo em cada unidade, com entradas, perdas e contagens, e o cadastro dos produtos vendidos.',
    icon: Package,
    step: 9,
    // Insumos, lançamentos e contagem (Stage 9.2) e produtos (Stage 9.1) são reais. As entregas
    // que faltam (nota de compra, ficha técnica, baixa pela venda, reposição) entram aqui com a tela.
    availability: 'live',
    optional: true,
    capabilities: [
      'Saldo de cada insumo por unidade',
      'Entrada, perda e contagem, com quem lançou e quando',
      'Estorno do que foi lançado errado',
      'Cadastro dos produtos vendidos, com o código do caixa',
    ],
  },
  {
    id: 'pos',
    label: 'Vendas',
    description: 'O que cada unidade vendeu, por dia e por produto, a partir do caixa.',
    icon: Receipt,
    step: 10,
    // Venda por arquivo (Stage 10.1) e Eyemobile (10.3) reais. O que falta entra aqui com a tela.
    availability: 'live',
    optional: true,
    capabilities: [
      'Venda do dia por arquivo, com modelo para baixar',
      'Sincronização com o Eyemobile, até 7 dias de uma vez',
      'Total de cada dia e do mês, e os dias que faltam importar',
      'O que foi vendido sem produto cadastrado',
    ],
  },
  {
    id: 'table-orders',
    label: 'Pedidos em mesa',
    description: 'O cliente pede pelo tablet da mesa ou pelo QR code no celular.',
    icon: UtensilsCrossed,
    step: 11,
    availability: 'planned',
    optional: true,
    capabilities: ['Cardápio digital', 'QR code por mesa', 'Fila de pedidos da cozinha'],
  },
  {
    id: 'delivery',
    label: 'Delivery',
    description: 'Entregadores e rotas de entrega.',
    icon: Truck,
    step: 12,
    availability: 'planned',
    optional: true,
    capabilities: ['Cadastro de entregadores', 'Roteirização', 'Acompanhamento da entrega'],
  },
  {
    id: 'billing',
    label: 'Assinatura',
    description: 'Auto-cadastro do restaurante, cobrança e onboarding guiado.',
    icon: CreditCard,
    step: 13,
    availability: 'planned',
    optional: true,
    capabilities: ['Planos e cobrança recorrente', 'Cadastro self-service', 'Onboarding guiado'],
  },
]

export function getModule(id: string): ProductModule | undefined {
  return MODULES.find((m) => m.id === id)
}

export const AVAILABILITY_LABELS: Record<ModuleAvailability, string> = {
  live: 'Disponível',
  preview: 'Prévia',
  planned: 'Planejado',
}
