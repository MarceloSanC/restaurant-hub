import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useMemo, useState } from 'react'
import { Controller, useForm, useWatch } from 'react-hook-form'
import { errorMessage, isApiError } from '@/shared/api/errors'
import { PLANNED, type UserSummary } from '@/shared/api/planned'
import type { Role, MyUnitResponse } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { PreviewBadge } from '@/shared/ui/callout'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTrigger } from '@/shared/ui/dialog'
import { FieldGroup, FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { grantableRoles } from '@/entities/session'
import { usersApi, usersKeys } from '../api'
import { buildAccessSchema, resolveUnitIds, type AccessValues } from '../schemas'
import { AccessFields } from './AccessFields'

/** Troca papel e unidades de um usuário — PREVISTO (`PATCH /users/{id}`, lacuna `userList`). */
export function EditAccessDialog({ user, actorRole, units }: { user: UserSummary; actorRole: Role; units: MyUnitResponse[] }) {
  const uid = useId()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const [serverError, setServerError] = useState<string | null>(null)
  const schema = useMemo(() => buildAccessSchema(actorRole, grantableRoles(actorRole)), [actorRole])
  const defaults: AccessValues = { role: user.role, unitIds: user.unit_ids }
  const form = useForm<AccessValues>({ resolver: zodResolver(schema), defaultValues: defaults })
  const { errors } = form.formState
  const role = useWatch({ control: form.control, name: 'role' })
  const mutation = useMutation({
    mutationFn: (values: AccessValues) =>
      usersApi.updateAccess(user.id, { role: values.role as Role, unit_ids: resolveUnitIds(values) }),
  })

  function onOpenChange(next: boolean) {
    setOpen(next)
    // Ao abrir E ao fechar: o formulário parte sempre do acesso atual.
    form.reset(defaults)
    setServerError(null)
  }

  async function submit(values: AccessValues) {
    setServerError(null)
    try {
      await mutation.mutateAsync(values)
      await queryClient.invalidateQueries({ queryKey: usersKeys.all })
      toast.success(`Acesso de ${user.email} atualizado.`)
      setOpen(false)
    } catch (error) {
      setServerError(
        isApiError(error) && error.isForbidden
          ? 'O servidor recusou a mudança: você só concede papéis que detém, nas unidades em que atua.'
          : errorMessage(error),
      )
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm" aria-label={`Editar acesso de ${user.email}`}>
          Editar acesso
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader
          title="Editar acesso"
          description={`Papel e unidades de ${user.email}. A mudança vale a partir da próxima renovação da sessão dela (em até 15 minutos).`}
        />
        <div>
          <PreviewBadge planned={PLANNED.userList} />
        </div>
        <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-5">
          <FieldGroup>
            <Controller
              control={form.control}
              name="unitIds"
              render={({ field }) => (
                <AccessFields
                  idPrefix={uid}
                  actorRole={actorRole}
                  units={units}
                  role={role}
                  onRoleChange={(value) => form.setValue('role', value, { shouldDirty: true, shouldValidate: form.formState.isSubmitted })}
                  roleError={errors.role?.message}
                  unitIds={field.value}
                  onUnitIdsChange={(ids) => {
                    field.onChange(ids)
                    if (form.formState.isSubmitted) void form.trigger('unitIds')
                  }}
                  unitsError={errors.unitIds?.message}
                />
              )}
            />
          </FieldGroup>
          <FormError message={serverError} />
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Cancelar</Button>
            </DialogClose>
            <Button type="submit" pending={form.formState.isSubmitting}>
              Salvar acesso
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
