import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import type { BandResult } from '@/shared/api/schema'
import { formatDayShort } from '@/shared/lib/format'
import { newId } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FieldGroup } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { Select } from '@/shared/ui/select'
import { formatBandTime } from '../lib/schedule-view'
import { MAX_DEMAND_QUANTITY } from './batch'
import { useEditor } from './context'
import { demandSchema, type DemandValues } from './schemas'

/**
 * "Adicionar função" a um turno: quantas pessoas de qual função (uma demanda por função;
 * N é alvo, não teto). Ao confirmar, segue direto para escolher quem trabalha nela.
 */
export function DemandForm({ band, onClose }: { band: BandResult; onClose: () => void }) {
  const { editor, functions, open } = useEditor()
  const taken = new Set(band.demands.map((d) => d.job_function_id))
  const available = functions.filter((f) => !taken.has(f.id))
  const form = useForm<DemandValues>({
    resolver: zodResolver(demandSchema),
    defaultValues: { jobFunctionId: available[0]?.id ?? '', quantity: 1 },
  })
  const { errors } = form.formState

  function submit(values: DemandValues) {
    const demandId = newId()
    editor.apply({
      op: 'declare_demand',
      demand_id: demandId,
      band_id: band.band_id,
      job_function_id: values.jobFunctionId,
      quantity: values.quantity,
    })
    // Menos cliques: a escolha de funcionário abre assim que o servidor devolve a função nova.
    if (values.quantity > 0) open({ kind: 'assign', demandId })
    else onClose()
  }

  return (
    <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title="Adicionar função"
        description={`Turno ${formatBandTime(band)} de ${formatDayShort(band.operational_day)}. Qual função este turno precisa e quantas pessoas. Em seguida você escolhe quem.`}
      />
      {available.length === 0 ? (
        <Callout tone="info" title={functions.length === 0 ? 'Nenhuma função cadastrada' : 'Todas as funções já estão neste turno'}>
          {functions.length === 0
            ? 'Cadastre as funções do restaurante em Equipe → Funções para poder montar a escala.'
            : 'Ajuste a quantidade de uma função que já está no turno, ou retire uma para trocá-la.'}
        </Callout>
      ) : (
        <FieldGroup>
          <Field id="demand-function" label="Função" error={errors.jobFunctionId?.message} required>
            {(aria) => (
              <Select {...aria} {...form.register('jobFunctionId')}>
                {available.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field
            id="demand-quantity"
            label="Quantidade de pessoas"
            description="É a meta do turno: dá para alocar menos (vaga em aberto) ou mais (com aviso)."
            error={errors.quantity?.message}
            required
          >
            {(aria) => (
              <Input
                type="number"
                inputMode="numeric"
                min={0}
                max={MAX_DEMAND_QUANTITY}
                step={1}
                {...aria}
                {...form.register('quantity', { valueAsNumber: true })}
              />
            )}
          </Field>
        </FieldGroup>
      )}
      <DialogFooter>
        <Button variant="outline" onClick={onClose}>
          Cancelar
        </Button>
        {available.length > 0 && <Button type="submit">Adicionar função</Button>}
      </DialogFooter>
    </form>
  )
}
