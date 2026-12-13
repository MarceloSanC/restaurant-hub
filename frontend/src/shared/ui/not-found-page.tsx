import { House, SearchX } from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'
import { Button } from './button'

/** 404 global — mantém a URL inválida na barra (o usuário pode corrigi-la). */
export function NotFoundPage() {
  const { pathname } = useLocation()
  return (
    <div className="flex flex-col items-center justify-center gap-4 py-24 text-center">
      <div className="flex size-12 items-center justify-center rounded-full bg-muted text-muted-foreground">
        <SearchX className="size-6" aria-hidden />
      </div>
      <h1 className="text-lg font-semibold">Página não encontrada</h1>
      <p className="max-w-md text-sm text-muted-foreground">O endereço “{pathname}” não existe. Verifique a URL ou volte ao início.</p>
      <Button asChild variant="outline">
        <Link to="/">
          <House aria-hidden />
          Voltar ao início
        </Link>
      </Button>
    </div>
  )
}
