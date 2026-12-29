import { API_PREFIX, apiFetch, type RequestOptions } from './client'
import type { PlannedRef } from './errors'
import type { paths } from './generated/types'
import type { HttpMethod } from './transport'

/**
 * O contrato do backend como o app o chama: sem `/api/v1`, que o cliente põe. O que não tem o prefixo
 * (`/health`) fica com o caminho inteiro.
 */
type Contract = {
  [P in keyof paths as P extends `${typeof API_PREFIX}${infer Route}` ? Route : P]: paths[P]
}

type OperationKey<M extends HttpMethod> = Lowercase<M>
/** Os caminhos que respondem ao método. */
type PathOf<M extends HttpMethod> = {
  [P in keyof Contract]: Contract[P] extends Record<OperationKey<M>, { responses: unknown }> ? P : never
}[keyof Contract]
type Operation<M extends HttpMethod, P extends PathOf<M>> = Contract[P][OperationKey<M> & keyof Contract[P]]

/** Uma opção da chamada: proibida se a rota não a tem, opcional se nada nela é obrigatório. */
type Option<Name extends string, Value> = [Value] extends [never]
  ? { [N in Name]?: never }
  : object extends Value
    ? { [N in Name]?: Value }
    : { [N in Name]: Value }

type Parameters<O, In extends 'path' | 'query'> = O extends { parameters: { [I in In]?: infer V } } ? Exclude<V, undefined> : never

/** Rota sem corpo recusa `body`. Corpo que não é JSON (CSV, XML) vai como arquivo. */
type BodyOption<O> = O extends { requestBody: { content: infer Content } }
  ? { body: Content extends { 'application/json': infer Json } ? Json : Blob }
  : { body?: never }

/** A credencial das páginas sem login; o nome do cabeçalho não diferencia maiúsculas, e por isso não é conferido. */
type HeadersOption<O> = O extends { parameters: { header?: infer H } }
  ? [Exclude<H, undefined>] extends [never]
    ? { headers?: never }
    : { headers: Record<string, string> }
  : { headers?: never }

type RootOption<P> = P extends keyof paths ? { root: true } : { root?: never }

type RouteOptions<O, P> = Pick<RequestOptions, 'auth' | 'signal'> &
  Option<'path', Parameters<O, 'path'>> &
  Option<'query', Parameters<O, 'query'>> &
  BodyOption<O> &
  HeadersOption<O> &
  RootOption<P>

type RouteArgs<Options> = object extends Options ? [options?: Options] : [options: Options]

/** Sem corpo (204), ou com corpo que o contrato não descreve (202), não há o que ler. */
type ContentOf<Response> = Response extends { content: { 'application/json': infer Json } }
  ? unknown extends Json
    ? void
    : Json
  : void
type ResponseOf<O> = O extends { responses: infer Responses }
  ? { [Status in keyof Responses & (200 | 201 | 202 | 204)]: ContentOf<Responses[Status]> }[keyof Responses & (200 | 201 | 202 | 204)]
  : never

const fill = (template: string, params: Record<string, string>) =>
  template.replace(/\{(\w+)\}/g, (_, name: string) => encodeURIComponent(String(params[name])))

type Call<M extends HttpMethod> = <P extends PathOf<M>>(
  path: P,
  ...options: RouteArgs<RouteOptions<Operation<M, P>, P>>
) => Promise<ResponseOf<Operation<M, P>>>

const call = <M extends HttpMethod>(method: M) =>
  ((template: string, { path = {}, ...request }: Pick<RequestOptions, 'body' | 'query'> & { path?: Record<string, string> } = {}) =>
    apiFetch(fill(template, path), { ...request, method })) as Call<M>

/**
 * As rotas REAIS, amarradas ao contrato gerado (ADR 0.0.0008): caminho, método, parâmetros, corpo e
 * resposta errados reprovam no `npm run typecheck`. O caminho é o do OpenAPI, sem `/api/v1` e com os
 * parâmetros à parte: `api.get('/units/{unit_id}/stock', { path: { unit_id: unitId } })`.
 *
 * Onde o contrato diz `string` e o fio só tem alguns valores, `schema.ts` tem o tipo estreito e a chamada
 * o afirma: `api.get('/users') as Promise<UserSummary[]>`.
 */
export const api = {
  get: call('GET'),
  post: call('POST'),
  put: call('PUT'),
  patch: call('PATCH'),
  delete: call('DELETE'),
}

/** Rota PREVISTA: o backend ainda não a tem, e o tipo é o suposto por quem chama (ADR 0.0.0003). */
export const fetchPlanned = <T>(path: string, options: RequestOptions & { planned: PlannedRef }) => apiFetch<T>(path, options)

/** Utilitário que só existe no servidor de demonstração, e nunca existirá no backend. */
export const fetchMockOnly = <T>(path: `/__mock/${string}`, options?: RequestOptions) => apiFetch<T>(path, options)
