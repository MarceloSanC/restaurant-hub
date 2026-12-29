/**
 * Aparência comum dos gráficos do hub (DESIGN.md §3): séries nas cores `--chart-N`, sempre
 * na mesma ordem; eixo e grade recessivos nos tokens neutros; texto nunca na cor da série.
 */
export const SERIES_COLORS = ['var(--chart-1)', 'var(--chart-2)', 'var(--chart-3)', 'var(--chart-4)', 'var(--chart-5)', 'var(--chart-6)'] as const

/** Tom neutro de "Outros": série além dos 6 slots nunca ganha um matiz gerado nem repete um slot. */
export const OTHER_SERIES_COLOR = 'var(--muted-foreground)'

/** Cor da N-ésima série. Não cicla: além da paleta, tudo cai no neutro de "Outros". */
export function seriesColor(index: number): string {
  return SERIES_COLORS[index] ?? OTHER_SERIES_COLOR
}

export const AXIS_TICK = { fill: 'var(--muted-foreground)', fontSize: 12 } as const
export const AXIS_LINE = { stroke: 'var(--border)' } as const
export const GRID_STROKE = 'var(--border)'
export const CURSOR_FILL = { fill: 'var(--muted)', fillOpacity: 0.6 } as const

/** Barras finas com a ponta de dados arredondada (4 px) e a base reta. */
export const BAR_SIZE = 14
export const BAR_RADIUS_UP: [number, number, number, number] = [4, 4, 0, 0]
export const BAR_RADIUS_RIGHT: [number, number, number, number] = [0, 4, 4, 0]

/** Horas para o eixo: os dados trafegam em minutos, o eixo lê melhor em horas cheias. Desconhecido não desenha barra. */
export const toHours = (minutes: number | null) => (minutes === null ? null : Math.round((minutes / 60) * 100) / 100)
