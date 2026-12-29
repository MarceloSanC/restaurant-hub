import { Check, Copy, Link2, MessageCircle } from 'lucide-react'
import { useState } from 'react'
import type { Courier, DeliveryRun, IssuedCourierLink } from '@/shared/api/schema'
import { formatInstant } from '@/shared/lib/format'
import { isLocalOrigin } from '@/shared/lib/origin'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { Skeleton } from '@/shared/ui/skeleton'
import { deliveriesApi } from '../api'
import { useCourierLink, useRefreshDeliveries } from '../hooks'
import { courierLinkUrl, whatsappNumber, whatsappUrl } from '../lib/courier-link'
import { deliveriesErrorMessage, isStale } from '../lib/messages'

/**
 * O link com que o entregador abre a saída no celular, sem login (ADR 12.4.0001 do backend). O código só
 * vem ao gerar: fica na memória desta tela e some ao sair dela. Quem o perde gera outro.
 */
export function CourierLinkPanel({ unitId, run, courier }: { unitId: string; run: DeliveryRun; courier: Courier | undefined }) {
  const refresh = useRefreshDeliveries(unitId)
  const link = useCourierLink(unitId, run.run_id)
  const [issued, setIssued] = useState<IssuedCourierLink | null>(null)
  const [pending, setPending] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const name = courier?.name ?? 'o entregador'
  const since = link.data?.issued_at ?? null
  // Trocado ou revogado em outro aparelho, ou a saída mudou de entregador: o que está na memória já não abre nada.
  const current = issued && since !== null && Date.parse(since) === Date.parse(issued.issued_at) ? issued : null

  async function issue() {
    const next = await deliveriesApi.issueCourierLink(unitId, run.run_id)
    setIssued(next)
    await refresh()
  }
  /** O erro aparece no diálogo de quem chamou; saída que já fechou só relê. */
  async function guarded(action: () => Promise<void>) {
    try {
      await action()
    } catch (error) {
      if (!isStale(error)) throw new Error(deliveriesErrorMessage(error), { cause: error })
      toast.info(deliveriesErrorMessage(error))
      await refresh()
    }
  }
  async function generate() {
    setPending(true)
    setProblem(null)
    try {
      await guarded(issue)
    } catch (error) {
      setProblem((error as Error).message)
    } finally {
      setPending(false)
    }
  }
  const revoke = () =>
    guarded(async () => {
      await deliveriesApi.revokeCourierLink(unitId, run.run_id)
      setIssued(null)
      toast.success('Link revogado: quem o tiver não vê mais esta saída.')
      await refresh()
    })

  return (
    <Card aria-label="Link do entregador">
      <CardHeader>
        <CardTitle>Link do entregador</CardTitle>
        <CardDescription>Com ele, {name} vê as paradas no celular e marca cada entrega, sem precisar de login.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {link.failure ? (
          <FormError message={deliveriesErrorMessage(link.failure)} />
        ) : !link.data ? (
          <Skeleton className="h-9 w-40" />
        ) : since === null ? (
          <Button className="self-start" pending={pending} onClick={() => void generate()}>
            {!pending && <Link2 aria-hidden />}
            Gerar link
          </Button>
        ) : (
          <>
            {current ? (
              <SharedLink url={courierLinkUrl(current.courier_token)} courier={courier} />
            ) : (
              <p className="text-sm text-muted-foreground">
                Um link vale desde {formatInstant(since)}. Por segurança, ele só aparece na hora em que é gerado: se ninguém o tem mais, troque por um novo.
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <ConfirmDialog
                trigger={<Button variant="outline">Trocar link</Button>}
                title="Trocar o link desta saída?"
                description={`O link atual para de funcionar na hora. Você precisa mandar o novo para ${name}.`}
                confirmLabel="Trocar link"
                onConfirm={() => guarded(issue)}
              />
              <ConfirmDialog
                trigger={<Button variant="outline">Revogar link</Button>}
                title="Revogar o link desta saída?"
                description={`${name} deixa de ver as paradas e de marcar as entregas pelo celular. Quem marca passa a ser só a equipe.`}
                confirmLabel="Revogar link"
                tone="destructive"
                onConfirm={revoke}
              />
            </div>
          </>
        )}
        <FormError message={problem} />
      </CardContent>
    </Card>
  )
}

function SharedLink({ url, courier }: { url: string; courier: Courier | undefined }) {
  const [copied, setCopied] = useState(false)
  const firstName = courier?.name.split(' ')[0] ?? ''

  async function copy() {
    try {
      await navigator.clipboard.writeText(url)
      setCopied(true)
      toast.success('Link copiado.')
    } catch {
      toast.error('Não foi possível copiar sozinho. Selecione o link e copie.')
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <Callout tone="warning" title="Quem tiver este link vê os clientes desta saída">
        Ele mostra nome, endereço e telefone, e deixa marcar as entregas. Mande só para {courier?.name ?? 'o entregador'}. O link não aparece de novo depois que
        você sair desta tela.
      </Callout>
      {isLocalOrigin() && (
        <Callout tone="warning" title="Este endereço só abre neste computador">
          O celular do entregador não chega em {window.location.origin}. Gere o link a partir do endereço publicado do sistema.
        </Callout>
      )}
      <p className="rounded-md bg-muted px-3 py-2 font-mono text-xs break-all text-foreground select-all">{url}</p>
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => void copy()}>
          {copied ? <Check aria-hidden /> : <Copy aria-hidden />}
          {copied ? 'Link copiado' : 'Copiar link'}
        </Button>
        <Button asChild variant="outline">
          <a href={whatsappUrl(courier?.phone ?? '', `Oi, ${firstName}! Suas entregas estão neste link: ${url}`)} target="_blank" rel="noopener noreferrer">
            <MessageCircle aria-hidden />
            Enviar pelo WhatsApp
          </a>
        </Button>
      </div>
      {courier && !whatsappNumber(courier.phone) && (
        <p className="text-xs text-muted-foreground">O telefone de {courier.name} está sem DDD: escolha a conversa dele no WhatsApp.</p>
      )}
    </div>
  )
}
