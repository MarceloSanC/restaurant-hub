import * as LabelPrimitive from '@radix-ui/react-label'
import type { ComponentProps, ReactNode } from 'react'
import { cn } from '@/shared/lib/utils'

export function Label({ className, ...props }: ComponentProps<typeof LabelPrimitive.Root>) {
  return (
    <LabelPrimitive.Root
      className={cn(
        'text-sm leading-none font-medium text-foreground peer-disabled:cursor-not-allowed peer-disabled:opacity-60',
        className,
      )}
      {...props}
    />
  )
}

/** Agrupa campos de um formulário com espaçamento padrão. */
export function FieldGroup({ className, ...props }: ComponentProps<'div'>) {
  return <div className={cn('flex flex-col gap-5', className)} {...props} />
}

interface FieldProps {
  /** `id` do controle — liga label, descrição e erro por `aria-*`. */
  id: string
  label: ReactNode
  description?: ReactNode
  error?: string
  required?: boolean
  className?: string
  /** Recebe os atributos ARIA que o controle deve espalhar. */
  children: (aria: FieldControlProps) => ReactNode
}

export interface FieldControlProps {
  id: string
  'aria-invalid': boolean | undefined
  'aria-describedby': string | undefined
  'aria-required': boolean | undefined
}

/**
 * Campo de formulário com label, descrição e erro acessíveis: o erro é anunciado
 * (`role="alert"`) e o controle recebe `aria-invalid` + `aria-describedby`.
 */
export function Field({ id, label, description, error, required, className, children }: FieldProps) {
  const descriptionId = description ? `${id}-description` : undefined
  const errorId = error ? `${id}-error` : undefined
  const describedBy = [descriptionId, errorId].filter(Boolean).join(' ') || undefined
  return (
    <div className={cn('flex flex-col gap-1.5', className)} data-invalid={error ? true : undefined}>
      <Label htmlFor={id}>
        {label}
        {required && (
          <span className="ml-0.5 text-negative" aria-hidden>
            *
          </span>
        )}
      </Label>
      {children({
        id,
        'aria-invalid': error ? true : undefined,
        'aria-describedby': describedBy,
        'aria-required': required || undefined,
      })}
      {description && (
        <p id={descriptionId} className="text-xs text-muted-foreground">
          {description}
        </p>
      )}
      {error && (
        <p id={errorId} role="alert" className="text-xs font-medium text-negative">
          {error}
        </p>
      )}
    </div>
  )
}

/** Conjunto de opções relacionadas (checkboxes/radios) com legenda. */
export function FieldSet({
  legend,
  description,
  error,
  className,
  children,
}: {
  legend: ReactNode
  description?: ReactNode
  error?: string
  className?: string
  children: ReactNode
}) {
  return (
    <fieldset className={cn('flex flex-col gap-2', className)} aria-invalid={error ? true : undefined}>
      <legend className="mb-1 text-sm font-medium text-foreground">{legend}</legend>
      {description && <p className="-mt-1 text-xs text-muted-foreground">{description}</p>}
      {children}
      {error && (
        <p role="alert" className="text-xs font-medium text-negative">
          {error}
        </p>
      )}
    </fieldset>
  )
}

/** Erro geral de formulário (não ligado a um campo — ex.: 409 do servidor). */
export function FormError({ message }: { message: string | null | undefined }) {
  if (!message) return null
  return (
    <p role="alert" className="rounded-md border border-negative/30 bg-negative/10 px-3 py-2 text-sm text-negative">
      {message}
    </p>
  )
}
