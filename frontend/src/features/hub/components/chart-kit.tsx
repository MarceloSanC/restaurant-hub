import { useEffect, useRef, useState, type ReactNode } from 'react'

/**
 * Moldura responsiva de um gráfico: mede a própria largura e só desenha quando ela existe.
 * Substitui o `ResponsiveContainer` do Recharts, que avisa e não desenha com pai sem
 * tamanho (aba em segundo plano, jsdom). O desenho é decorativo para leitor de tela — o
 * conteúdo acessível é o resumo e a tabela que acompanham cada gráfico.
 */
export function ChartFrame({
  height = 260,
  children,
}: {
  height?: number
  children: (size: { width: number; height: number }) => ReactNode
}) {
  const ref = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)

  useEffect(() => {
    const element = ref.current
    if (!element) return
    // O observer dispara já na primeira observação, com a largura inicial.
    const observer = new ResizeObserver(() => setWidth(Math.floor(element.clientWidth)))
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  return (
    <div ref={ref} aria-hidden="true" className="w-full" style={{ height }}>
      {width > 0 && children({ width, height })}
    </div>
  )
}

/** Legenda em HTML: a cor identifica a série, o texto fica na tinta normal. */
export function ChartLegend({ items }: { items: ReadonlyArray<{ label: string; color: string }> }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground" aria-label="Legenda">
      {items.map((item) => (
        <li key={item.label} className="flex items-center gap-1.5">
          <span className="size-2.5 shrink-0 rounded-xs" style={{ backgroundColor: item.color }} aria-hidden />
          {item.label}
        </li>
      ))}
    </ul>
  )
}

export interface ChartTooltipProps {
  active?: boolean
  label?: unknown
  payload?: ReadonlyArray<{ name?: unknown; value?: unknown; color?: string }>
  formatValue: (value: number) => string
  formatLabel?: (label: string) => string
}

/** Tooltip dos gráficos: rótulo do ponto + valor de cada série já formatado em PT-BR. */
export function ChartTooltip({ active, label, payload, formatValue, formatLabel }: ChartTooltipProps) {
  if (!active || !payload || payload.length === 0) return null
  const title = typeof label === 'string' || typeof label === 'number' ? String(label) : ''
  return (
    <div className="rounded-md border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      {title && <p className="mb-1 font-medium">{formatLabel ? formatLabel(title) : title}</p>}
      <ul className="flex flex-col gap-0.5">
        {payload.map((entry) => (
          <li key={String(entry.name)} className="flex items-center gap-2">
            <span className="size-2 shrink-0 rounded-xs" style={{ backgroundColor: entry.color }} aria-hidden />
            <span className="text-muted-foreground">{String(entry.name)}</span>
            <span className="tabular ml-auto pl-3 font-medium">{typeof entry.value === 'number' ? formatValue(entry.value) : 'Não se sabe'}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Cartão de gráfico: desenho + frase-resumo (sempre) + tabela dos dados. */
export function ChartSummary({ children }: { children: ReactNode }) {
  return <p className="text-sm text-muted-foreground">{children}</p>
}
