import { Callout } from '@/shared/ui/callout'

/** Resultado do 500 `internal_error`: gravou, mas o e-mail de convite não saiu. */
export function InviteNotSentCallout({ email, scope }: { email: string; scope: 'restaurant' | 'owner' }) {
  return (
    <Callout tone="warning" title="Gravado, mas o convite não foi enviado">
      {scope === 'restaurant' ? 'O restaurante e o dono foram gravados' : 'A conta do dono foi gravada como pendente'}, mas o
      servidor não conseguiu enviar o e-mail para <strong className="text-foreground">{email}</strong>.{' '}
      {scope === 'restaurant'
        ? 'Não repita o cadastro: isso criaria um segundo restaurante.'
        : 'Não repita o convite: o e-mail já está registrado.'}{' '}
      Para enviar de novo, use “Corrigir e-mail” ao lado do dono na lista, mesmo que o endereço esteja certo.
    </Callout>
  )
}
