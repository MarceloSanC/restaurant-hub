import { Copy } from 'lucide-react'
import { Button } from '@/shared/ui/button'
import { toast } from '@/shared/ui/misc'

/** Identificador opaco em fonte mono, com botão de copiar (é o que o diretório local pede). */
export function CopyId({ id, label }: { id: string; label: string }) {
  async function copy() {
    try {
      await navigator.clipboard.writeText(id)
      toast.success('Identificador copiado.')
    } catch {
      toast.error('Não foi possível copiar. Selecione o identificador e copie manualmente.')
    }
  }
  return (
    <span className="inline-flex max-w-full items-center gap-1">
      <code className="truncate font-mono text-xs text-muted-foreground">{id}</code>
      <Button variant="ghost" size="icon-sm" className="size-6 shrink-0" aria-label={label} onClick={() => void copy()}>
        <Copy aria-hidden />
      </Button>
    </span>
  )
}
