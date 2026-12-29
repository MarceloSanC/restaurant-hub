import { zodResolver } from '@hookform/resolvers/zod'
import { Store } from 'lucide-react'
import { useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { Link } from 'react-router-dom'
import { env } from '@/shared/config/env'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Checkbox } from '@/shared/ui/controls'
import { Field, FieldGroup, FormError, Label } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { AuthLayout } from './AuthLayout'
import { SIGNUP_NAME_MAX, signupSchema, type SignupValues } from './schemas'
import { SignupClosed } from './SignupClosed'
import { isSignupClosed, signupApi, signupErrorMessage } from './signup-api'

/**
 * Cadastro público de um restaurante. A resposta é a mesma com ou sem conta no e-mail (ADR 13.5.0002 do
 * backend): o que aconteceu vai na mensagem, e a tela não sugere qual foi o caso.
 */
export function SignupPage() {
  const [closed, setClosed] = useState(env.signupTermsVersion === null)
  if (closed || !env.signupTermsVersion) return <SignupClosed />
  return <SignupForm termsVersion={env.signupTermsVersion} onClosed={() => setClosed(true)} />
}

function SignupForm({ termsVersion, onClosed }: { termsVersion: string; onClosed: () => void }) {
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
      if (isSignupClosed(error)) onClosed()
      else setProblem(signupErrorMessage(error))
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
    <AuthLayout title="Cadastre seu restaurante" description="Você confirma o e-mail, define a senha e já entra como dono.">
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
