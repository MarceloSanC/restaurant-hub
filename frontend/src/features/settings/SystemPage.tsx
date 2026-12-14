import { useQuery } from '@tanstack/react-query'
import { Activity, FlaskConical, Server } from 'lucide-react'
import { API_PREFIX } from '@/shared/api/client'
import { isApiError } from '@/shared/api/errors'
import { PLANNED } from '@/shared/api/planned'
import { branding } from '@/shared/config/branding'
import { env } from '@/shared/config/env'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout, PreviewBadge } from '@/shared/ui/callout'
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
          <HealthCheck />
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

/** Healthcheck SOB DEMANDA — rota prevista (Stage 6.3): não roda sozinha ao abrir a tela. */
function HealthCheck() {
  const health = useQuery({ queryKey: systemKeys.health(), queryFn: systemApi.health, enabled: false, retry: false, gcTime: 0 })
  const notAvailable = isApiError(health.error) && health.error.isNotAvailable

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="outline" size="sm" pending={health.isFetching} onClick={() => void health.refetch()}>
          <Activity aria-hidden />
          Verificar o servidor
        </Button>
        {env.apiMode === 'mock' && <PreviewBadge planned={PLANNED.health} />}
      </div>
      {health.isFetching ? null : notAvailable ? (
        <Callout tone="info" title="Verificação do servidor em desenvolvimento">
          {PLANNED.health.title} chega com a Stage {PLANNED.health.stage} do backend. Até lá, se as telas carregam, o servidor
          está respondendo.
        </Callout>
      ) : health.isError ? (
        <Callout tone="negative" title="O servidor não respondeu">
          {health.error.message}
        </Callout>
      ) : health.data ? (
        <Callout
          tone={health.data.status === 'ok' && health.data.database === 'ok' ? 'positive' : 'warning'}
          title={health.data.status === 'ok' ? 'Servidor respondendo' : 'Servidor respondendo com degradação'}
        >
          Versão {health.data.version} · banco de dados {health.data.database === 'ok' ? 'disponível' : 'indisponível'}.
        </Callout>
      ) : null}
    </div>
  )
}
