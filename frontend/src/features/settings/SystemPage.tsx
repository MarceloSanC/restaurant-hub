import { useQuery } from '@tanstack/react-query'
import { Activity, FlaskConical, Server } from 'lucide-react'
import { API_PREFIX } from '@/shared/api/client'
import { branding } from '@/shared/config/branding'
import { env } from '@/shared/config/env'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { useDocumentTitle } from '@/shared/ui/page'
import { systemApi, systemKeys } from './api'
import { AvailabilityMatrix } from './components/AvailabilityMatrix'
import { DemoTools } from './components/DemoTools'

/**
 * Configurações → Sistema e API: em que modo a interface está rodando, para onde ela
 * aponta, o que o backend ainda não entrega (matriz gerada de `PLANNED`) e — só no modo
 * demonstração — as ferramentas da demo.
 */
export function SystemPage() {
  useDocumentTitle('Sistema e API')
  const mock = env.apiMode === 'mock'

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>Conexão com a API</CardTitle>
          <CardDescription>De onde vêm os dados que esta interface mostra.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-5">
          <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-[11rem_1fr]">
            <dt className="text-muted-foreground">Modo</dt>
            <dd className="flex flex-col gap-1">
              {mock ? (
                <>
                  <Badge variant="info" className="w-fit">
                    <FlaskConical aria-hidden />
                    Demonstração
                  </Badge>
                  <span className="text-muted-foreground">
                    Os dados são de exemplo e vivem neste navegador. Nenhuma requisição sai para o servidor e nada é
                    gravado de verdade.
                  </span>
                </>
              ) : (
                <>
                  <Badge variant="positive" className="w-fit">
                    <Server aria-hidden />
                    API real
                  </Badge>
                  <span className="text-muted-foreground">
                    Os dados vêm do servidor do {branding.appName}. Recursos que o backend ainda não entrega aparecem como
                    “em desenvolvimento”.
                  </span>
                </>
              )}
            </dd>
            <dt className="text-muted-foreground">Endereço da API</dt>
            <dd className="flex flex-col gap-1">
              <code className="font-mono text-xs break-all text-foreground">
                {env.apiBaseUrl}
                {API_PREFIX}
              </code>
              {mock && <span className="text-muted-foreground">Configurado, mas não é chamado no modo demonstração.</span>}
            </dd>
          </dl>
          {!mock && <HealthCheck />}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Disponibilidade dos recursos</CardTitle>
          <CardDescription>
            O que esta interface já prevê e o backend ainda não entrega.{' '}
            {mock
              ? 'No modo demonstração todos funcionam com dados de exemplo.'
              : 'Com a API real, cada um aparece como “em desenvolvimento” até a Stage correspondente chegar.'}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <AvailabilityMatrix mode={env.apiMode} />
        </CardContent>
      </Card>

      {mock && <DemoTools />}
    </div>
  )
}

/**
 * Verificação SOB DEMANDA (`GET /health`): não roda sozinha ao abrir a tela. Só existe com a API
 * real, porque a demonstração não tem servidor para verificar.
 */
function HealthCheck() {
  const health = useQuery({ queryKey: systemKeys.health(), queryFn: systemApi.health, enabled: false, retry: false, gcTime: 0 })

  return (
    <div className="flex flex-col gap-3">
      <Button variant="outline" size="sm" className="w-fit" pending={health.isFetching} onClick={() => void health.refetch()}>
        <Activity aria-hidden />
        Verificar o servidor
      </Button>
      <div aria-live="polite">
        {health.isFetching ? null : health.isError ? (
          <Callout tone="negative" title="O servidor não respondeu">
            {health.error.message}
          </Callout>
        ) : health.data?.status === 'ok' ? (
          <Callout tone="positive" title="Servidor no ar">
            O servidor e o banco de dados estão respondendo.
          </Callout>
        ) : health.data ? (
          <Callout tone="warning" title="Servidor no ar, banco de dados sem resposta">
            As telas não conseguem ler nem gravar até o banco voltar. A causa está no registro do servidor.
          </Callout>
        ) : null}
      </div>
    </div>
  )
}
