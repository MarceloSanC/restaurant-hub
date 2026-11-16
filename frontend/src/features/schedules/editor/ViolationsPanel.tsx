import { CircleAlert, CircleCheck, TriangleAlert } from 'lucide-react'
import type { Violation } from '@/shared/api/planned'
import { Badge } from '@/shared/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Checkbox, Separator } from '@/shared/ui/controls'
import { Label } from '@/shared/ui/field'
import { describeViolation, POLICY_INFO } from '@/entities/schedule'
import { PolicyViolations } from '../components/ViolationList'
import { violationSignature } from '../lib/schedule-view'
import { isAcknowledged } from './batch'
import { useEditor } from './context'

function Section({ title, count, tone, children }: { title: string; count: number; tone: 'negative' | 'warning' | 'neutral'; children: React.ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-2">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-foreground">
        {title}
        <Badge variant={tone} className="tabular">
          {count}
        </Badge>
      </h3>
      {children}
    </section>
  )
}

function Sentence({ violation }: { violation: Violation }) {
  const { lookups } = useEditor()
  return (
    <>
      <span className="text-xs font-medium text-foreground">{POLICY_INFO[violation.policy].label}</span>
      <span className="text-sm text-muted-foreground">{describeViolation(violation, lookups)}</span>
    </>
  )
}

/**
 * O que o servidor aponta sobre o lote: BLOQUEIOS (têm de sair), AVISOS introduzidos por
 * esta edição (cada um pede aceite explícito) e o que JÁ EXISTIA na escala (só informa —
 * nunca impede nem pede aceite).
 */
export function ViolationsPanel() {
  const { editor, lookups } = useEditor()
  const { blocking, warnings, existing, accepted } = editor
  const clean = blocking.length === 0 && warnings.length === 0
  return (
    <Card aria-label="Violações da edição">
      <CardHeader>
        <CardTitle>O que esta edição causa</CardTitle>
        <CardDescription>Avaliado pelo servidor a cada alteração, com as regras do restaurante.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4" aria-live="polite">
        {clean && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <CircleCheck className="size-4 shrink-0 text-positive" aria-hidden />
            {editor.batch.length === 0 ? 'Nenhuma alteração pendente.' : 'As alterações pendentes não introduzem bloqueio nem aviso.'}
          </p>
        )}

        {blocking.length > 0 && (
          <Section title="Bloqueios" count={blocking.length} tone="negative">
            <p className="text-xs text-muted-foreground">Precisam ser corrigidos para publicar.</p>
            <ul className="flex flex-col gap-2">
              {blocking.map((v) => (
                <li key={violationSignature(v)} className="flex gap-2 rounded-md border border-negative/30 bg-negative/10 p-2.5">
                  <CircleAlert className="mt-0.5 size-4 shrink-0 text-negative" aria-hidden />
                  <span className="flex min-w-0 flex-col gap-0.5">
                    <Sentence violation={v} />
                  </span>
                </li>
              ))}
            </ul>
          </Section>
        )}

        {warnings.length > 0 && (
          <Section title="Avisos" count={warnings.length} tone="warning">
            <p className="text-xs text-muted-foreground">Dá para publicar, desde que você aceite cada um conscientemente.</p>
            <ul className="flex flex-col gap-2">
              {warnings.map((v) => {
                const id = `ack-${violationSignature(v)}`
                return (
                  <li key={id} className="flex flex-col gap-2 rounded-md border border-warning/50 bg-warning/15 p-2.5">
                    <span className="flex gap-2">
                      <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning-text" aria-hidden />
                      <span className="flex min-w-0 flex-col gap-0.5">
                        <Sentence violation={v} />
                      </span>
                    </span>
                    <span className="flex items-center gap-2 pl-6">
                      <Checkbox
                        id={id}
                        checked={isAcknowledged(v, accepted)}
                        onCheckedChange={(checked) => editor.acknowledge(v, checked === true)}
                        aria-label={`Aceito conscientemente: ${describeViolation(v, lookups)}`}
                      />
                      <Label htmlFor={id} className="text-xs font-medium">
                        Aceito conscientemente
                      </Label>
                    </span>
                  </li>
                )
              })}
            </ul>
          </Section>
        )}

        {existing.length > 0 && (
          <>
            <Separator />
            <Section title="Já existiam na escala" count={existing.length} tone="neutral">
              <p className="text-xs text-muted-foreground">
                Vêm de versões gravadas ou de mudanças no cadastro e na configuração. Não impedem a publicação nem pedem aceite.
              </p>
              <div className="max-h-72 overflow-y-auto pr-1">
                <PolicyViolations violations={existing} lookups={lookups} />
              </div>
            </Section>
          </>
        )}
      </CardContent>
    </Card>
  )
}
