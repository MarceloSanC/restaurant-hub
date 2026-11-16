import { Search } from 'lucide-react'
import { useId, useState } from 'react'
import type { BandResult, DemandResult } from '@/shared/api/planned'
import { formatDayShort, formatMinutes } from '@/shared/lib/format'
import { newId } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Checkbox } from '@/shared/ui/controls'
import { DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Label } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { shiftPreferenceLabel } from '@/entities/staff'
import { formatBandTime, functionLabel } from '../lib/schedule-view'
import { buildCandidates, filterCandidates, type Candidate } from './assign-candidates'
import { useEditor } from './context'

function hoursLine(c: Candidate): string {
  return c.contractedMinutes === null
    ? `Sob demanda · ${formatMinutes(c.scheduledMinutes)} na semana`
    : `${formatMinutes(c.scheduledMinutes)} de ${formatMinutes(c.contractedMinutes)} contratadas`
}

/** Escolher quem ocupa uma vaga: os ativos da unidade, com as dicas para decidir. */
export function AssignForm({ band, demand, onClose }: { band: BandResult; demand: DemandResult; onClose: () => void }) {
  const { editor, employees, functions, totals } = useEditor()
  const [search, setSearch] = useState('')
  const [extra, setExtra] = useState(false)
  const searchId = useId()
  const extraId = useId()
  const functionNames = new Map(functions.map((f) => [f.id, f.name]))
  const candidates = filterCandidates(buildCandidates(employees, band, demand, totals), search)
  const name = functionLabel(demand)

  function assign(c: Candidate) {
    editor.apply({
      op: 'assign_employee',
      assignment_id: newId(),
      demand_id: demand.demand_id,
      employee_id: c.employee.id,
      ...(extra ? { counts_toward_workload: false } : {}),
    })
    onClose()
  }

  return (
    <div className="flex min-h-0 flex-col gap-4">
      <DialogHeader
        title={`Alocar em ${name}`}
        description={`Turno ${formatBandTime(band.time_range)} de ${formatDayShort(band.operational_day)} · ${demand.assignments.length} de ${demand.quantity} vagas ocupadas.`}
      />
      <div className="flex flex-col gap-3">
        <div className="relative">
          <Label htmlFor={searchId} className="sr-only">
            Buscar funcionário
          </Label>
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input
            id={searchId}
            type="search"
            placeholder="Buscar funcionário"
            className="pl-9"
            autoFocus
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="flex items-center gap-2">
          <Checkbox id={extraId} checked={extra} onCheckedChange={(v) => setExtra(v === true)} />
          <Label htmlFor={extraId} className="font-normal">
            Alocar como extra (as horas não contam para a carga contratada)
          </Label>
        </div>
      </div>
      {candidates.length === 0 ? (
        <p className="py-6 text-center text-sm text-muted-foreground">
          {employees.some((e) => e.active) ? 'Ninguém encontrado com esse nome.' : 'Esta unidade ainda não tem funcionários ativos.'}
        </p>
      ) : (
        <ul className="flex max-h-[50dvh] flex-col gap-1.5 overflow-y-auto pr-1" aria-label="Funcionários da unidade">
          {candidates.map((c) => (
            <li key={c.employee.id}>
              <button
                type="button"
                disabled={c.inBand}
                onClick={() => assign(c)}
                aria-label={`Alocar ${c.employee.name}`}
                className="flex w-full flex-col gap-1 rounded-md border border-border bg-card px-3 py-2 text-left transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden disabled:cursor-not-allowed disabled:opacity-60"
              >
                <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="text-sm font-medium text-foreground">{c.employee.name}</span>
                  {c.inBand && <Badge variant="neutral">Já está neste turno</Badge>}
                  {c.unavailable && <Badge variant="negative">Indisponível neste horário</Badge>}
                  {!c.holdsFunction && <Badge variant="warning">Não tem esta função</Badge>}
                </span>
                <span className="text-xs text-muted-foreground">
                  {c.employee.job_function_ids.map((id) => functionNames.get(id) ?? 'Função removida').join(', ')}
                </span>
                <span className="tabular text-xs text-muted-foreground">
                  {hoursLine(c)} · Prefere: {shiftPreferenceLabel(c.employee.shift_preference).toLowerCase()}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <DialogFooter>
        <Button variant="outline" onClick={onClose}>
          Fechar
        </Button>
      </DialogFooter>
    </div>
  )
}
