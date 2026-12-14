import { Clock, EllipsisVertical, Minus, Plus, Trash2, UserPlus } from 'lucide-react'
import type { BandResult, DemandResult } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import { formatDayLong, formatDayShort, formatMinutes } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Tooltip } from '@/shared/ui/controls'
import { Menu, MenuContent, MenuItem, MenuTrigger } from '@/shared/ui/menu'
import { AssignmentSummary, CoverageBadge, DemandFill, OrphanBadge } from '../components/schedule-parts'
import { bandsOfDay, coverageOf, formatBandTime, functionLabel } from '../lib/schedule-view'
import { MAX_DEMAND_QUANTITY, pendingQuantity } from './batch'
import { DayActions } from './DayActions'
import { useEditor } from './context'

function DemandEditor({ band, demand }: { band: BandResult; demand: DemandResult }) {
  const { editor, flagged, open } = useEditor()
  const name = functionLabel(demand)
  // O N do passo parte do que já foi PEDIDO (lote), não do que o servidor devolveu por último.
  const quantity = pendingQuantity(editor.batch, demand.demand_id, editor.index) ?? demand.quantity
  const setQuantity = (next: number) => editor.apply({ op: 'change_demand_quantity', demand_id: demand.demand_id, quantity: next })
  const hasPeople = demand.assignments.length > 0
  return (
    <li className="flex flex-col gap-1.5 rounded-md bg-muted/40 px-1.5 py-2" aria-label={`Função ${name}`}>
      {/* Uma linha só: nome (cortado com "…", completo na dica), selo N/M, − e + e lixeira. */}
      <div className="flex items-center gap-1">
        <Tooltip content={name}>
          <span tabIndex={0} className="min-w-0 flex-1 truncate text-sm font-medium text-foreground focus-visible:outline-hidden">
            {name}
          </span>
        </Tooltip>
        <span className="sr-only" aria-label={`${quantity} vagas de ${name}`}>
          {quantity}
        </span>
        <div className="flex shrink-0 items-center gap-0.5">
          <DemandFill demand={demand} />
          <OrphanBadge demand={demand} />
          <Button
            variant="ghost"
            size="icon-xs"
            className="text-negative hover:bg-negative/10"
            aria-label={`Diminuir vagas de ${name}`}
            disabled={quantity <= 0}
            onClick={() => setQuantity(quantity - 1)}
          >
            <Minus aria-hidden />
          </Button>
          <Button
            variant="ghost"
            size="icon-xs"
            className="text-positive hover:bg-positive/10"
            aria-label={`Aumentar vagas de ${name}`}
            disabled={quantity >= MAX_DEMAND_QUANTITY || !demand.function_enabled_in_unit}
            onClick={() => setQuantity(quantity + 1)}
          >
            <Plus aria-hidden />
          </Button>
          <Button
            variant="ghost"
            size="icon-xs"
            aria-label={`Retirar ${name} do turno`}
            title={hasPeople ? 'Desaloque as pessoas antes de retirar a função' : undefined}
            disabled={hasPeople}
            onClick={() => editor.apply({ op: 'withdraw_demand', demand_id: demand.demand_id })}
          >
            <Trash2 aria-hidden />
          </Button>
        </div>
      </div>
      <ul className="flex flex-wrap gap-1.5">
        {demand.assignments.map((a) => (
          <li key={a.assignment_id} className="max-w-full">
            <button
              type="button"
              onClick={() => open({ kind: 'assignment', assignmentId: a.assignment_id })}
              aria-label={`${a.display_name}, ${formatMinutes(a.worked_minutes)} — ajustar alocação`}
              className={cn(
                'flex min-h-9 max-w-full items-center rounded-md border border-border bg-card px-2.5 py-1 text-xs shadow-xs transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden',
                flagged.get(a.assignment_id) === 'block' && 'border-negative/60',
                flagged.get(a.assignment_id) === 'warn' && 'border-warning',
              )}
            >
              <AssignmentSummary assignment={a} flag={flagged.get(a.assignment_id)} />
            </button>
          </li>
        ))}
        <li>
          <Button
            variant={demand.assignments.length < demand.quantity ? 'outline' : 'ghost'}
            size="sm"
            className="min-h-9"
            aria-label={`Alocar em ${name}, turno ${formatBandTime(band)}`}
            onClick={() => open({ kind: 'assign', demandId: demand.demand_id })}
          >
            <UserPlus aria-hidden />
            Alocar
          </Button>
        </li>
      </ul>
    </li>
  )
}

function BandEditor({ band }: { band: BandResult }) {
  const { editor, open } = useEditor()
  const time = formatBandTime(band)
  const people = band.demands.reduce((n, d) => n + d.assignments.length, 0)
  return (
    <article className="flex flex-col gap-2 rounded-md border border-border bg-background/60 p-1" aria-label={`Turno ${time}`}>
      <header className="flex items-center justify-between gap-2">
        <div className="flex flex-wrap items-baseline gap-x-2">
          <h4 className="tabular flex items-center gap-1.5 text-sm font-semibold text-foreground">
            <Clock className="size-3.5 text-muted-foreground" aria-hidden />
            {time}
          </h4>
          <span className="text-xs text-muted-foreground">
            {band.break_minutes > 0 ? `intervalo ${formatMinutes(band.break_minutes)}` : 'sem intervalo'}
          </span>
        </div>
        <Menu>
          <MenuTrigger asChild>
            <Button variant="ghost" size="icon-sm" aria-label={`Ações do turno ${time}`}>
              <EllipsisVertical aria-hidden />
            </Button>
          </MenuTrigger>
          <MenuContent>
            <MenuItem onSelect={() => open({ kind: 'band', day: band.operational_day, bandId: band.band_id })}>
              Editar horário e intervalo
            </MenuItem>
            <MenuItem
              tone="destructive"
              disabled={people > 0}
              onSelect={() => editor.apply({ op: 'disable_band', band_id: band.band_id })}
            >
              {people > 0 ? 'Desabilitar turno (desaloque as pessoas antes)' : 'Desabilitar turno'}
            </MenuItem>
          </MenuContent>
        </Menu>
      </header>
      {band.demands.length === 0 ? (
        <p className="text-xs text-muted-foreground">Sem função ainda: diga quais funções este turno precisa.</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {band.demands.map((demand) => (
            <DemandEditor key={demand.demand_id} band={band} demand={demand} />
          ))}
        </ul>
      )}
      <Button variant="outline" size="sm" className="self-start" onClick={() => open({ kind: 'demand', bandId: band.band_id })}>
        <Plus aria-hidden />
        Adicionar função
      </Button>
    </article>
  )
}

/**
 * Um dia operacional como CARTÃO da tela de Escala: turnos → funções → pessoas, tudo
 * acionável, e "Adicionar turno" no fim do cartão (o próximo passo natural de quem monta).
 */
export function DayEditor({ day, today = false }: { day: IsoDate; today?: boolean }) {
  const { editor, open, copyDay, copyingDay } = useEditor()
  const bands = bandsOfDay(editor.current.bands, day)
  return (
    <section
      aria-label={formatDayLong(day)}
      className={cn('flex flex-col gap-2.5 rounded-lg border border-border bg-card p-2 shadow-xs', today && 'border-accent')}
    >
      <header className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-foreground capitalize">{formatDayShort(day)}</h3>
        <span className="flex items-center gap-1.5">
          {today && <Badge variant="accent">Hoje</Badge>}
          {bands.length > 0 && <CoverageBadge coverage={coverageOf(bands)} short />}
        </span>
      </header>
      {bands.length === 0 ? (
        <p className="text-xs text-muted-foreground">Sem turno.</p>
      ) : (
        bands.map((band) => <BandEditor key={band.band_id} band={band} />)
      )}
      <DayActions
        day={day}
        disabled={copyingDay !== null}
        copying={copyingDay === day}
        onAdd={() => open({ kind: 'band', day })}
        onCopy={() => copyDay(day)}
      />
    </section>
  )
}
