import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge, type BadgeVariant } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/shared/ui/card'
import { AVAILABILITY_LABELS, MODULES, useModulePreferences, type ModuleAvailability } from '@/entities/modules'
import { useSession } from '@/entities/session'

const TONE: Record<ModuleAvailability, BadgeVariant> = { live: 'positive', preview: 'info', planned: 'neutral' }

/** Faixa de módulos da página inicial: o que este restaurante usa e em que pé cada um está. */
export function ModulesStrip() {
  const { tenantId } = useSession()
  const { preferences } = useModulePreferences(tenantId)
  const modules = MODULES.filter((m) => preferences[m.id] !== false)

  return (
    <Card>
      <CardHeader>
        <CardTitle>Módulos</CardTitle>
        <CardDescription>O que o restaurante usa hoje e o que vem nos próximos passos do produto.</CardDescription>
      </CardHeader>
      <CardContent>
        <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
          {modules.map((module) => {
            const Icon = module.icon
            return (
              <li key={module.id}>
                <Link
                  to={`/modulos/${module.id}`}
                  className="flex h-full items-center gap-3 rounded-md border border-border p-3 transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
                >
                  <Icon className="size-5 shrink-0 text-muted-foreground" aria-hidden />
                  <span className="min-w-0 flex-1 text-sm font-medium">{module.label}</span>
                  <Badge variant={TONE[module.availability]}>{AVAILABILITY_LABELS[module.availability]}</Badge>
                </Link>
              </li>
            )
          })}
        </ul>
      </CardContent>
      <CardFooter className="justify-end">
        <Button asChild variant="ghost" size="sm">
          <Link to="/modulos">
            Ver todos os módulos
            <ArrowRight aria-hidden />
          </Link>
        </Button>
      </CardFooter>
    </Card>
  )
}
