import { Circle, CircleCheck } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'

export interface SetupStep {
  id: string
  title: string
  description: string
  /** `null` = ainda não dá para saber (dado indisponível). */
  done: boolean | null
  /** Onde resolver; ausente quando o papel não pode fazer este passo. */
  to?: string
  action?: string
}

/** "Primeiros passos" de um restaurante recém-criado: unidade → funções → equipe → escala. */
export function GettingStarted({ steps }: { steps: readonly SetupStep[] }) {
  const next = steps.find((step) => step.done === false)
  const completed = steps.filter((step) => step.done).length
  return (
    <Card>
      <CardHeader>
        <CardTitle>Primeiros passos</CardTitle>
        <CardDescription>
          {completed} de {steps.length} concluídos. Cada passo libera o seguinte: sem função não há equipe, sem equipe não há
          escala.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <ol className="flex flex-col">
          {steps.map((step, index) => {
            const isNext = step.id === next?.id
            return (
              <li key={step.id} className="flex items-start gap-3 border-b border-border py-3 last:border-0">
                {step.done ? (
                  <CircleCheck className="mt-0.5 size-5 shrink-0 text-positive" aria-hidden />
                ) : (
                  <Circle className="mt-0.5 size-5 shrink-0 text-muted-foreground" aria-hidden />
                )}
                <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <p className="text-sm font-medium">
                    {index + 1}. {step.title}{' '}
                    <span className="font-normal text-muted-foreground">
                      — {step.done ? 'feito' : step.done === null ? 'a conferir' : 'pendente'}
                    </span>
                  </p>
                  <p className="text-sm text-muted-foreground">{step.description}</p>
                </div>
                {!step.done && step.to && step.action && (
                  <Button asChild size="sm" variant={isNext ? 'default' : 'outline'} className="shrink-0">
                    <Link to={step.to}>{step.action}</Link>
                  </Button>
                )}
              </li>
            )
          })}
        </ol>
      </CardContent>
    </Card>
  )
}
