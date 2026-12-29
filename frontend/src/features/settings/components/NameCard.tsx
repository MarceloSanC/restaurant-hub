import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { errorMessage } from '@/shared/api/errors'
import { PERSON_NAME_MAX, personNameField } from '@/shared/lib/person-name'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { usersKeys } from '@/entities/users'
import { workspaceApi, workspaceKeys } from '@/entities/workspace'

const nameSchema = z.object({ name: personNameField })
type NameValues = z.infer<typeof nameSchema>

/** O nome da própria conta: só a pessoa o muda (ADR 0.0.0039 do backend). `platform`: conta da administração. */
export function NameCard({ name, platform }: { name: string | null; platform: boolean }) {
  const queryClient = useQueryClient()
  const form = useForm<NameValues>({ resolver: zodResolver(nameSchema), defaultValues: { name: name ?? '' } })
  const save = useMutation({
    mutationFn: (values: NameValues) => workspaceApi.changeMyName({ name: values.name || null }),
    onSuccess: (_, values) => {
      toast.success(values.name ? 'Nome salvo.' : 'Nome apagado.')
      form.reset(values)
      void queryClient.invalidateQueries({ queryKey: workspaceKeys.all })
      void queryClient.invalidateQueries({ queryKey: usersKeys.all })
    },
  })

  return (
    <Card>
      <CardHeader>
        <CardTitle>Seu nome</CardTitle>
        <CardDescription>
          {platform
            ? 'É o nome da sua conta de administração. Os restaurantes não o veem.'
            : 'Mostra à equipe quem lançou um pedido, uma nota ou um movimento de estoque. Só você muda o seu.'}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={form.handleSubmit((values) => save.mutate(values))} noValidate className="flex max-w-md flex-col gap-4">
          <Field
            id="account-name"
            label="Nome (opcional)"
            description="Para tirar o nome, deixe em branco e salve."
            error={form.formState.errors.name?.message}
          >
            {(aria) => <Input autoComplete="name" maxLength={PERSON_NAME_MAX} {...aria} {...form.register('name')} />}
          </Field>
          <FormError message={save.isError ? errorMessage(save.error) : null} />
          <div>
            <Button type="submit" pending={save.isPending}>
              Salvar nome
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  )
}
