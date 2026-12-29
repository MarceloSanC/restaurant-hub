import { zodResolver } from '@hookform/resolvers/zod'
import { MailCheck } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link } from 'react-router-dom'
import { errorMessage, isApiError } from '@/shared/api/errors'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { authApi } from '@/entities/session'
import { AuthLayout } from './AuthLayout'
import { waitBeforeRetry } from './attempt-limit'
import { forgotSchema, type ForgotValues } from './schemas'

function resetErrorMessage(error: unknown): string {
  if (isApiError(error) && error.status === 429) {
    return `Foram muitos pedidos seguidos. Veja se o link já chegou por e-mail; se não, espere ${waitBeforeRetry(error)} e peça de novo.`
  }
  return errorMessage(error)
}

/**
 * Pedido de redefinição. O backend responde 202 SEMPRE (não revela se a conta existe),
 * então a confirmação é sempre a mesma. Serve também para reenviar convite perdido:
 * funciona para conta pendente (A.2).
 */
export function ForgotPasswordPage() {
  const [sentTo, setSentTo] = useState<string | null>(null)
  const [serverError, setServerError] = useState<string | null>(null)
  const form = useForm<ForgotValues>({ resolver: zodResolver(forgotSchema), defaultValues: { email: '' } })
  const { errors, isSubmitting } = form.formState

  async function submit(values: ForgotValues) {
    setServerError(null)
    try {
      await authApi.requestPasswordReset({ email: values.email })
      setSentTo(values.email)
    } catch (error) {
      setServerError(resetErrorMessage(error))
    }
  }

  return (
    <AuthLayout
      title="Redefinir senha"
      description="Enviamos um link para você criar uma senha nova. Também serve para quem perdeu o convite."
    >
      {sentTo ? (
        <div className="flex flex-col gap-4">
          <Callout tone="positive" title="Verifique seu e-mail">
            Se existir uma conta para <strong className="text-foreground">{sentTo}</strong>, o link chega em instantes. Ele vale 30
            minutos.
          </Callout>
          <Button asChild variant="outline">
            <Link to="/login">Voltar para o login</Link>
          </Button>
        </div>
      ) : (
        <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-5">
          <Field id="email" label="E-mail da conta" error={errors.email?.message} required>
            {(aria) => <Input type="email" autoComplete="email" autoFocus spellCheck={false} {...aria} {...form.register('email')} />}
          </Field>
          <FormError message={serverError} />
          <Button type="submit" pending={isSubmitting}>
            <MailCheck aria-hidden />
            Enviar link
          </Button>
          <Link to="/login" className="text-center text-sm text-accent underline-offset-4 hover:underline">
            Voltar para o login
          </Link>
        </form>
      )}
    </AuthLayout>
  )
}
