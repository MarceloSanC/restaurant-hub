import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import type { DiningTable } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { tableTitle } from '@/entities/table-orders'
import { tableOrdersApi } from '../api'
import { useRefreshTableOrders } from '../hooks'
import { tableOrdersErrorMessage } from '../lib/messages'
import { TABLE_NAME_MAX, tableSchema, type TableValues } from '../schemas'

/** `table: null` cria uma nova. */
export interface TableTarget {
  table: DiningTable | null
}

/** Criar ou renomear uma mesa. O formulário nasce de novo a cada abertura. */
export function TableDialog({ unitId, target, onClose }: { unitId: string; target: TableTarget | null; onClose: () => void }) {
  return (
    <Dialog open={target !== null} onOpenChange={(open) => !open && onClose()}>
      {target && (
        <DialogContent size="sm">
          <TableForm unitId={unitId} table={target.table} onClose={onClose} />
        </DialogContent>
      )}
    </Dialog>
  )
}

function TableForm({ unitId, table, onClose }: { unitId: string; table: DiningTable | null; onClose: () => void }) {
  const refresh = useRefreshTableOrders(unitId)
  const form = useForm<TableValues>({ resolver: zodResolver(tableSchema), defaultValues: { name: table?.name ?? '' } })
  const { errors, isSubmitting } = form.formState
  const [problem, setProblem] = useState<string | null>(null)

  async function submit({ name }: TableValues) {
    setProblem(null)
    try {
      const saved = table ? await tableOrdersApi.updateTable(unitId, table.table_id, { name }) : await tableOrdersApi.createTable(unitId, { name })
      toast.success(table ? `Agora esta mesa se chama ${saved.name}.` : `${tableTitle(saved.name)} criada.`)
      void refresh()
      onClose()
    } catch (error) {
      setProblem(tableOrdersErrorMessage(error))
    }
  }

  return (
    <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title={table ? `Renomear ${tableTitle(table.name)}` : 'Nova mesa'}
        description={table ? 'O QR code já impresso continua valendo; só o nome escrito nele fica antigo.' : 'Use o nome que a equipe já fala: o número da mesa ou “Varanda 1”.'}
      />
      <Field id="table-name" label="Nome ou número" error={errors.name?.message} required>
        {(aria) => <Input autoFocus autoComplete="off" maxLength={TABLE_NAME_MAX} placeholder="Ex.: 12" {...aria} {...form.register('name')} />}
      </Field>
      <FormError message={problem} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={isSubmitting}>
          {table ? 'Salvar nome' : 'Criar mesa'}
        </Button>
      </DialogFooter>
    </form>
  )
}
