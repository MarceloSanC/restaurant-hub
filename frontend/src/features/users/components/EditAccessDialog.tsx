import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useMemo, useState } from 'react'
import { Controller, useForm, useWatch } from 'react-hook-form'
import { errorMessage, isApiError } from '@/shared/api/errors'
import type { Role, MyUnitResponse, UpdateUserAccessRequest, UserSummary } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTrigger } from '@/shared/ui/dialog'
import { FieldGroup, FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { grantableRoles } from '@/entities/session'
import { accessChange } from '../access'
import { usersApi, usersKeys } from '@/entities/users'
import { buildAccessSchema, resolveUnitIds, type AccessValues } from '../schemas'
import { AccessFields } from './AccessFields'

/** Motivo da recusa na língua de quem edita; o que não for regra de acesso segue como veio. */
function refusalMessage(error: unknown, user: UserSummary): string {
  if (isApiError(error) && error.isForbidden) {
    return 'O servidor recusou a mudança: você só altera e concede papéis que detém, nas unidades em que atua. Feche e abra de novo para ver o acesso atual desta pessoa.'
  }
  // A própria conta (o outro 409) não chega aqui: a lista não oferece editá-la.
  if (isApiError(error) && error.isConflict && user.role === 'owner') {
    return 'Este é o único dono com conta ativa, e o restaurante não pode ficar sem dono. Convide outro dono e, quando ele definir a senha, mude este acesso.'
  }
  return errorMessage(error)
}

/** Troca papel e unidades de um usuário (`PATCH /users/{id}`, backend #328). */
export function EditAccessDialog({
  user,
  actorRole,
  units,
  size = 'sm',
}: {
  user: UserSummary
  actorRole: Role
  units: MyUnitResponse[]
  /** Tamanho do botão que abre: `default` no celular, pelo alvo de toque. */
  size?: 'sm' | 'default'
}) {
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
    mutationFn: (body: UpdateUserAccessRequest) => usersApi.updateAccess(user.id, body),
  })

  function onOpenChange(next: boolean) {
    setOpen(next)
    // Ao abrir E ao fechar: o formulário parte sempre do acesso atual.
    form.reset(defaults)
    // Recusa costuma ser acesso mudado por outra pessoa: a lista é relida ao fechar.
    if (!next && serverError) void queryClient.invalidateQueries({ queryKey: usersKeys.all })
    setServerError(null)
  }

  async function submit(values: AccessValues) {
    setServerError(null)
    const body = accessChange(user, { role: values.role as Role, unitIds: resolveUnitIds(values) })
    if (!body) {
      setOpen(false)
      return
    }
    try {
      await mutation.mutateAsync(body)
      await queryClient.invalidateQueries({ queryKey: usersKeys.all })
      toast.success(`Acesso de ${user.email} atualizado.`)
      setOpen(false)
    } catch (error) {
      setServerError(refusalMessage(error, user))
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button variant="outline" size={size} aria-label={`Editar acesso de ${user.email}`}>
          Editar acesso
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader
          title="Editar acesso"
          description={`Papel e unidades de ${user.email}. A mudança vale na hora. Se tirar algum acesso, a pessoa sai do sistema e precisa entrar de novo.`}
        />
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
