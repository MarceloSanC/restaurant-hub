import { Copy, Trash2, UserCheck, UserMinus } from 'lucide-react'
import type { ReactNode } from 'react'
import type { Employee } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from '@/shared/ui/card'
import type { LifecycleAction } from './LifecycleDialogs'

/**
 * Aba "Ações": o ciclo de vida do cadastro, com a consequência de cada ação escrita
 * antes do botão. Os diálogos de confirmação são os mesmos do menu do cabeçalho.
 */
export function LifecycleTab({ employee, onAction }: { employee: Employee; onAction: (action: LifecycleAction) => void }) {
  return (
    <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-3">
      {employee.active ? (
        <ActionCard
          title="Desligar"
          action={
            <Button variant="outline" onClick={() => onAction('terminate')}>
              <UserMinus aria-hidden />
              Desligar funcionário
            </Button>
          }
        >
          <p>Para quem saiu da equipe. O cadastro sai da lista e das novas escalas, mas fica no histórico e pode ser recontratado.</p>
          <p>
            {employee.user_id
              ? 'As sessões do login vinculado são encerradas quando a conta é de funcionário e não tem outro cadastro ativo nesta unidade.'
              : 'Este cadastro não tem login, então nenhum acesso é afetado.'}
          </p>
        </ActionCard>
      ) : (
        <ActionCard
          title="Recontratar"
          action={
            <Button onClick={() => onAction('rehire')}>
              <UserCheck aria-hidden />
              Recontratar funcionário
            </Button>
          }
        >
          <p>Este cadastro está desligado. Recontratar o devolve à lista da equipe com funções, jornada e indisponibilidades preservadas.</p>
        </ActionCard>
      )}

      <ActionCard
        title="Copiar para outra unidade"
        action={
          <Button variant="outline" onClick={() => onAction('copy')}>
            <Copy aria-hidden />
            Copiar para outra unidade
          </Button>
        }
      >
        <p>Para quem trabalha em mais de uma unidade. Cria um cadastro novo na unidade escolhida com os mesmos dados.</p>
        <p>A cópia é independente — alterar um cadastro não muda o outro — e o login não é copiado.</p>
      </ActionCard>

      <ActionCard
        title="Apagar cadastro"
        action={
          <Button variant="destructive" onClick={() => onAction('delete')}>
            <Trash2 aria-hidden />
            Apagar cadastro
          </Button>
        }
      >
        <p>Só para cadastro criado por engano: o registro some de vez, sem histórico.</p>
        <p>
          {employee.user_id
            ? 'Este cadastro tem login vinculado e, por isso, não pode ser apagado: desligue em vez de apagar.'
            : 'Cadastro com login não pode ser apagado — nesse caso, desligue.'}
        </p>
      </ActionCard>
    </div>
  )
}

function ActionCard({ title, action, children }: { title: string; action: ReactNode; children: ReactNode }) {
  return (
    <Card className="h-full">
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-2 text-sm text-muted-foreground">{children}</CardContent>
      <CardFooter className="justify-end">{action}</CardFooter>
    </Card>
  )
}
