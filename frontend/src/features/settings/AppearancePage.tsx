import { Monitor, Moon, RotateCcw, Sun, type LucideIcon } from 'lucide-react'
import { useId, type ReactNode } from 'react'
import { cn } from '@/shared/lib/utils'
import { ACCENT_PRESETS, DEFAULT_APPEARANCE, useAppearance, type Density, type ThemePreference } from '@/shared/theme/appearance'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { RadioGroup, RadioItem } from '@/shared/ui/controls'
import { toast } from '@/shared/ui/misc'
import { useDocumentTitle } from '@/shared/ui/page'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'

const THEMES: Array<{ value: ThemePreference; label: string; hint: string; icon: LucideIcon }> = [
  { value: 'light', label: 'Claro', hint: 'Fundo claro, bom para ambientes iluminados.', icon: Sun },
  { value: 'dark', label: 'Escuro', hint: 'Fundo escuro, descansa a vista à noite.', icon: Moon },
  { value: 'system', label: 'Sistema', hint: 'Acompanha o tema do seu aparelho.', icon: Monitor },
]

const DENSITIES: Array<{ value: Density; label: string; hint: string }> = [
  { value: 'comfortable', label: 'Confortável', hint: 'Mais respiro entre as linhas das tabelas.' },
  { value: 'compact', label: 'Compacta', hint: 'Mais linhas visíveis na mesma tela.' },
]

/** Acento padrão do tema (espelho de `--accent` em `src/index.css`) — só para pintar a amostra. */
const DEFAULT_ACCENT = { light: 'oklch(0.56 0.15 42)', dark: 'oklch(0.7 0.14 45)' } as const

const CARD_OPTION =
  'flex cursor-pointer items-start gap-3 rounded-lg border border-border p-3 transition-colors hover:bg-muted/50 has-[[data-state=checked]]:border-accent has-[[data-state=checked]]:bg-accent/5 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring'

function OptionCard({ id, value, children }: { id: string; value: string; children: ReactNode }) {
  return (
    <label htmlFor={id} className={CARD_OPTION}>
      <RadioItem id={id} value={value} className="mt-0.5" />
      <span className="flex min-w-0 flex-col gap-0.5">{children}</span>
    </label>
  )
}

/**
 * Configurações → Aparência: tema, cor de destaque e densidade. Preferência pessoal, por
 * navegador (conforto visual — não é dado do restaurante). Cada escolha vale na hora.
 */
export function AppearancePage() {
  useDocumentTitle('Aparência')
  const uid = useId()
  const { appearance, resolvedTheme, update, reset } = useAppearance()
  const isDefault =
    appearance.theme === DEFAULT_APPEARANCE.theme &&
    appearance.accent === DEFAULT_APPEARANCE.accent &&
    appearance.density === DEFAULT_APPEARANCE.density

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>Tema</CardTitle>
          <CardDescription>Vale só neste navegador. Em outro aparelho, escolha de novo.</CardDescription>
        </CardHeader>
        <CardContent>
          <RadioGroup
            aria-label="Tema"
            value={appearance.theme}
            onValueChange={(value) => update({ theme: value as ThemePreference })}
            className="grid gap-3 sm:grid-cols-3"
          >
            {THEMES.map((theme) => (
              <OptionCard key={theme.value} id={`${uid}-theme-${theme.value}`} value={theme.value}>
                <span className="flex items-center gap-1.5 text-sm font-medium text-foreground">
                  <theme.icon className="size-4" aria-hidden />
                  {theme.label}
                </span>
                <span className="text-xs text-muted-foreground">{theme.hint}</span>
              </OptionCard>
            ))}
          </RadioGroup>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Cor de destaque</CardTitle>
          <CardDescription>A cor dos botões principais, dos links e dos itens selecionados.</CardDescription>
        </CardHeader>
        <CardContent>
          <RadioGroup
            aria-label="Cor de destaque"
            value={appearance.accent}
            onValueChange={(value) => update({ accent: value })}
            className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3"
          >
            {ACCENT_PRESETS.map((preset) => {
              const color = (resolvedTheme === 'dark' ? preset.dark : preset.light) ?? DEFAULT_ACCENT[resolvedTheme]
              return (
                <label key={preset.id} htmlFor={`${uid}-accent-${preset.id}`} className={cn(CARD_OPTION, 'items-center')}>
                  <RadioItem id={`${uid}-accent-${preset.id}`} value={preset.id} />
                  <span className="size-6 shrink-0 rounded-full border border-border" style={{ backgroundColor: color }} aria-hidden />
                  <span className="text-sm font-medium text-foreground">{preset.label}</span>
                </label>
              )
            })}
          </RadioGroup>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Densidade</CardTitle>
          <CardDescription>Quanto espaço as linhas das tabelas ocupam.</CardDescription>
        </CardHeader>
        <CardContent>
          <RadioGroup
            aria-label="Densidade"
            value={appearance.density}
            onValueChange={(value) => update({ density: value as Density })}
            className="grid gap-3 sm:grid-cols-2"
          >
            {DENSITIES.map((density) => (
              <OptionCard key={density.value} id={`${uid}-density-${density.value}`} value={density.value}>
                <span className="text-sm font-medium text-foreground">{density.label}</span>
                <span className="text-xs text-muted-foreground">{density.hint}</span>
              </OptionCard>
            ))}
          </RadioGroup>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Prévia</CardTitle>
          <CardDescription>Amostra visual de botões, selos e tabela com as suas escolhas.</CardDescription>
        </CardHeader>
        {/* Amostra só visual: `inert` tira os controles de mentira do teclado e do leitor de tela. */}
        <CardContent className="flex flex-col gap-4" inert>
          <div className="flex flex-wrap items-center gap-2">
            <Button>Publicar escala</Button>
            <Button variant="outline">Cancelar</Button>
            <Badge variant="accent">Destaque</Badge>
            <Badge variant="positive">Ativo</Badge>
            <Badge variant="warning">Convite pendente</Badge>
            <span className="text-sm text-accent underline underline-offset-4">Um link</span>
          </div>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Funcionário</TableHead>
                <TableHead>Função</TableHead>
                <TableHead className="text-right">Horas na semana</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {[
                ['Ana Souza', 'Atendente', '44h'],
                ['Bruno Lima', 'Cozinheiro', '40h30'],
                ['Carla Mendes', 'Auxiliar de cozinha', '36h'],
              ].map(([name, job, hours]) => (
                <TableRow key={name}>
                  <TableCell className="font-medium">{name}</TableCell>
                  <TableCell>{job}</TableCell>
                  <TableCell className="tabular text-right">{hours}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <div>
        <Button
          variant="outline"
          disabled={isDefault}
          onClick={() => {
            reset()
            toast.success('Aparência padrão restaurada.')
          }}
        >
          <RotateCcw aria-hidden />
          Restaurar aparência padrão
        </Button>
      </div>
    </div>
  )
}
