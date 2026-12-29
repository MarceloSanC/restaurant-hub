import { zodResolver } from '@hookform/resolvers/zod'
import { Store } from 'lucide-react'
import { useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { Link } from 'react-router-dom'
import { errorCode } from '@/shared/api/errors'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Checkbox } from '@/shared/ui/controls'
import { Field, FieldGroup, FormError, Label } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { Skeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { AuthLayout } from './AuthLayout'
import { SIGNUP_NAME_MAX, signupSchema, type SignupValues } from './schemas'
import { SignupClosed } from './SignupClosed'
import { isSignupClosed, signupApi, signupErrorMessage } from './signup-api'
import { useSignupAvailability } from './useSignupAvailability'

const TITLE = 'Cadastre seu restaurante'

/**
 * Cadastro público de um restaurante. A resposta é a mesma com ou sem conta no e-mail (ADR 13.5.0002 do
 * backend): o que aconteceu vai na mensagem, e a tela não sugere qual foi o caso.
 */
export function SignupPage() {
  const [closed, setClosed] = useState(false)
  const { data, error, refetch } = useSignupAvailability()
  if (closed || (data && !data.terms_version)) return <SignupClosed />
  if (data?.terms_version) {
    return <SignupForm termsVersion={data.terms_version} onClosed={() => setClosed(true)} onTermsChanged={() => void refetch()} />
  }
  return (
    <AuthLayout title={TITLE}>
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : (
        <div aria-busy="true" aria-label="Carregando" className="flex flex-col gap-5">
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-14 w-full" />
        </div>
      )}
    </AuthLayout>
  )
}

interface SignupFormProps {
  termsVersion: string
  onClosed: () => void
  /** A versão aceita já não é a atual: buscar a nova. */
  onTermsChanged: () => void
}

function SignupForm({ termsVersion, onClosed, onTermsChanged }: SignupFormProps) {
  const [sentTo, setSentTo] = useState<string | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const form = useForm<SignupValues>({
    resolver: zodResolver(signupSchema),
    defaultValues: { restaurantName: '', ownerName: '', email: '', acceptsTerms: false },
  })
  const { errors, isSubmitting } = form.formState

  async function submit({ restaurantName, ownerName, email }: SignupValues) {
    setProblem(null)
    try {
      await signupApi.request({
        restaurant_name: restaurantName,
        owner_name: ownerName,
        email,
        accepted_terms_version: termsVersion,
      })
      setSentTo(email)
    } catch (error) {
      if (isSignupClosed(error)) return onClosed()
      setProblem(signupErrorMessage(error))
      if (errorCode(error) === 'terms_version_outdated') {
        // O aceite era do texto anterior.
        form.setValue('acceptsTerms', false)
        onTermsChanged()
      }
    }
  }

  if (sentTo !== null) {
    return (
      <AuthLayout title="Confira seu e-mail">
        <Callout tone="positive" title="Pedido recebido">
          Enviamos uma mensagem para <strong className="wrap-anywhere text-foreground">{sentTo}</strong> com o próximo passo. Se ela não
          chegar em alguns minutos, olhe a caixa de spam e confira se o endereço está certo.
        </Callout>
        <Button variant="outline" onClick={() => setSentTo(null)}>
          Corrigir o e-mail
        </Button>
        <Link to="/login" className="text-center text-sm text-accent underline-offset-4 hover:underline">
          Ir para o login
        </Link>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title={TITLE} description="Você confirma o e-mail, define a senha e já entra como dono.">
      <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-5">
        <FieldGroup>
          <Field id="restaurant-name" label="Nome do restaurante" error={errors.restaurantName?.message} required>
            {(aria) => <Input autoComplete="organization" autoFocus maxLength={SIGNUP_NAME_MAX} {...aria} {...form.register('restaurantName')} />}
          </Field>
          <Field id="owner-name" label="Seu nome" error={errors.ownerName?.message} required>
            {(aria) => <Input autoComplete="name" maxLength={SIGNUP_NAME_MAX} {...aria} {...form.register('ownerName')} />}
          </Field>
          <Field id="email" label="E-mail" error={errors.email?.message} description="É com ele que você vai entrar." required>
            {(aria) => <Input type="email" autoComplete="email" spellCheck={false} {...aria} {...form.register('email')} />}
          </Field>
          <Controller
            control={form.control}
            name="acceptsTerms"
            render={({ field }) => (
              <div className="flex flex-col gap-1.5">
                <div className="flex items-start gap-2">
                  <Checkbox
                    id="accepts-terms"
                    ref={field.ref}
                    checked={field.value}
                    onCheckedChange={(checked) => field.onChange(checked === true)}
                    onBlur={field.onBlur}
                    aria-invalid={errors.acceptsTerms ? true : undefined}
                    aria-describedby={errors.acceptsTerms ? 'accepts-terms-link accepts-terms-error' : 'accepts-terms-link'}
                    className="mt-px"
                  />
                  <Label htmlFor="accepts-terms" className="leading-snug">
                    Li e aceito os termos de uso
                  </Label>
                </div>
                <p id="accepts-terms-link" className="pl-6 text-xs text-muted-foreground">
                  <Link to="/termos" target="_blank" rel="noopener" className="text-accent underline underline-offset-4">
                    Ler os termos de uso
                  </Link>{' '}
                  (versão {termsVersion}, texto pendente)
                </p>
                {errors.acceptsTerms && (
                  <p id="accepts-terms-error" role="alert" className="pl-6 text-xs font-medium text-negative">
                    {errors.acceptsTerms.message}
                  </p>
                )}
              </div>
            )}
          />
        </FieldGroup>
        <FormError message={problem} />
        <Button type="submit" pending={isSubmitting}>
          <Store aria-hidden />
          Cadastrar restaurante
        </Button>
        <Link to="/login" className="text-center text-sm text-accent underline-offset-4 hover:underline">
          Já tenho conta
        </Link>
      </form>
    </AuthLayout>
  )
}
