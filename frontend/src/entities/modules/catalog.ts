import {
  BarChart3,
  CalendarClock,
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
 * estático; o que muda por restaurante é QUAIS aparecem (`server-settings.ts`).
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
  /** O dono pode desligar? (a escala é o núcleo do produto; o servidor recusa). */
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
    description: 'Marcações do relógio Control iD e previsto × realizado sem conferência manual.',
    icon: Fingerprint,
    step: 7,
    // Sincronização pelo botão, previsto × realizado, pessoas do relógio e tolerâncias (Stage 7.5) são reais.
    availability: 'live',
    optional: true,
    capabilities: [
      'Leitura do relógio Control iD pelo RHiD, a pedido',
      'Atrasos, faltas, batidas esquecidas e marcações fora da escala',
      'Ligação de cada pessoa do relógio ao funcionário',
      'Tolerâncias configuráveis',
    ],
  },
  {
    id: 'hub',
    label: 'Hub de análise',
    description: 'Painéis para a direção: cobertura, horas e uso de extras, por unidade e na Unidade Geral.',
    icon: BarChart3,
    step: 8,
    // Os quatro painéis por unidade e na Unidade Geral (Stages 8.1 e 8.2) são reais.
    availability: 'live',
    optional: true,
    capabilities: [
      'Cobertura da demanda',
      'Horas contratadas × escaladas × cumpridas',
      'Horas sob demanda e período extra da jornada fixa, cada um no seu número',
      'Comparativo entre unidades',
    ],
  },
  {
    id: 'inventory',
    label: 'Estoque',
    description: 'Quanto há de cada insumo em cada unidade, com nota de compra, perdas e contagens, e os produtos vendidos com a ficha técnica.',
    icon: Package,
    step: 9,
    // Reais: produtos, insumos, lançamentos, contagem, nota de compra, ficha técnica, baixa pela venda e
    // reposição (Stages 9.1 a 9.7).
    availability: 'live',
    optional: true,
    capabilities: [
      'Saldo de cada insumo por unidade',
      'Entrada, perda e contagem, com quem lançou e quando',
      'Estorno do que foi lançado errado',
      'Nota de compra pelo XML do fornecedor, com caixa virando quilo ou peça',
      'Cadastro dos produtos vendidos, com o código do caixa e a ficha técnica',
      'Baixa da venda do dia pela ficha técnica, com o que ficou de fora e por quê',
      'Ponto de reposição, lista do que falta e aviso por e-mail',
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
    description: 'As mesas do salão, o cardápio, os pedidos de cada mesa, feitos pela equipe ou pelo cliente, e a fila da cozinha.',
    icon: UtensilsCrossed,
    step: 11,
    // Mesas, atendimento, fila, cardápio e a página do cliente (Stages 11.1 a 11.4 do backend) são reais.
    availability: 'live',
    optional: true,
    capabilities: [
      'Mesas da unidade, com QR code para imprimir',
      'Pedidos e conta de cada atendimento',
      'Fila da cozinha, na tela fixa ou no celular',
      'Cardápio com preço, descrição e ordem, e o esgotado de cada unidade',
      'Pedido do cliente pelo QR code da mesa, sem baixar nada nem criar conta',
    ],
  },
  {
    id: 'delivery',
    label: 'Delivery',
    description: 'As entregas de cada unidade, quem leva cada uma e em que ordem.',
    icon: Truck,
    step: 12,
    // Entregadores, entregas, saídas e o link do entregador (Stages 12.2 a 12.4 do backend) são reais.
    availability: 'live',
    optional: true,
    capabilities: [
      'Entregas do dia, com endereço e valor a receber',
      'Saídas por entregador, com a ordem das paradas e o valor somado',
      'Entregue ou não entregue em cada parada, com o motivo',
      'Link para o entregador acompanhar a saída no celular',
    ],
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
