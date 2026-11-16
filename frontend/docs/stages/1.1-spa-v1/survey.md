---
title: Levantamento — Stage 1.1 (SPA v1)
description: O que foi levantado antes de escrever o frontend — decisões já tomadas no projeto, padrões do repositório de referência, contrato do backend e skills públicas de design/frontend
when-use: Para entender de onde veio cada escolha de arquitetura e de padrão desta Stage
status: done
created_at: 2026-11-09
updated_at: 2026-11-16
---

# Levantamento — Stage 1.1

Três frentes de levantamento rodaram em paralelo antes da primeira linha de código.

## 1. O que o projeto já tinha decidido

| Decisão | Fonte |
|---|---|
| Frontend em **repositório separado** (`restaurant-hub-frontend`), com roadmap próprio espelhando os Steps de produto | `restaurant-hub/docs/overview.md` §6–§7, `roadmap.md` (cabeçalho, "ROADMAP-2") |
| Stack: React 19, TypeScript 5.9, Vite 8, Tailwind CSS 4, TanStack Query 5, React Router 7, Radix UI, Recharts, Vitest; tipos gerados do OpenAPI (`openapi-typescript`, contract-first) | `overview.md` §6 |
| Padrões do `erp-intel-frontend` como referência | `overview.md` §6, §10 |
| Web responsivo atende o funcionário no celular (sem app nativo); PT-BR sem i18n na v1 | `overview.md` §3 "Fora do escopo" |
| Um Step de produto só é `done` quando backend **e** frontend entregam | `roadmap.md` (cabeçalho) |

## 2. Padrões do repositório de referência (`erp-intel-frontend`)

**Copiado:** camadas `app / features / shared` com `shared` sem domínio; alias `@/`; um único cliente HTTP
(`apiFetch`) que traduz falha em `ApiError` com mensagem PT-BR; ponte `schema.ts` sobre os tipos gerados;
modo mock ligado por `VITE_USE_MOCK` e decidido num único ponto; hooks de dados com chave explícita;
páginas com estados exclusivos (carregando, erro, vazio, dado); primitivas shadcn-style (Radix + CVA);
tokens oklch em `:root`/`.dark` expostos por `@theme inline`; branding white-label; lazy por página;
gates `typecheck`/`lint`/`build`/`test`/`test:coverage`; commits `<tipo>(<escopo>): <desc> [N.M/task-NN]`.

**Não copiado** (33 fraquezas levantadas; as que mudam a arquitetura viraram ADR):

| Fraqueza no molde | O que este repo faz | ADR |
|---|---|---|
| `tsconfig` sem `strict` | `strict` + `noUncheckedIndexedAccess` | 0.0.0002 |
| Regra de camadas só por revisão; features importando features | ESLint `no-restricted-imports` por camada + camada `entities` | 0.0.0001 |
| `generated/types.ts` "não editar" escrito à mão; `gen:api` nunca adotado | tipos gerados de fato do OpenAPI real (snapshot versionado) | 0.0.0003 |
| Mock casa só por prefixo de path, ignora método e corpo | servidor em memória com método + padrão de path, estado e permissões | 0.0.0004 |
| Sem mensagem para 403/404/409; sem tratamento global de 401 | envelope `{detail, type}` do backend; 401 → renovação única → repetição | 0.0.0006 |
| Token em localStorage sem renovação; unidades vindas de env | sessão com refresh single-flight entre abas; unidades do `GET /me` (lacuna) com diretório local | 0.0.0006, 0.0.0007 |
| Deny-list de cobertura exclui `app/`, `auth`, `theme` e quase todo `shared/ui` | gate global sem exclusões de código próprio | 0.0.0005 |
| Skills e CLAUDE.md apontando para arquivos que não existem mais | docs escritos contra o código real desta Stage | — |

## 3. Contrato do backend

Catálogo completo em [`survey-backend.md`](survey-backend.md). Resumo do que molda a SPA:

- **27 operações reais** sob `/api/v1` (22 paths no `openapi.snapshot.json`): 10 de identity (auth,
  restaurantes, unidades, usuários) e 17 de staff (4 de funções, 13 de funcionários). Só duas são GET.
- **Lacunas que nenhuma Stage prevê** — a mais grave: não existe `GET /me` nem listagem de unidades,
  usuários ou restaurantes; o JWT traz papel e tenant, mas não as unidades. Registradas em
  [`../../backend-requests.md`](../../backend-requests.md).
- **Refresh com rotação e detecção de reuso**: reapresentar um refresh usado revoga todas as sessões.
- **Erro em envelope fixo**; o 422 de schema não diz qual campo falhou → validação obrigatória no cliente.
- **Sem política de senha** no servidor → política no cliente.
- **Escala**: application pronta (7 use cases, 11 operações em lote, 9 políticas), HTTP só na Stage 4.5.
- **Previsto**: 3.10, 3.11, 4.4–4.8, Steps 5–8; Steps 9–13 sem decomposição.

## 4. Skills públicas de design e frontend

Seis skills avaliadas, baixadas byte a byte e **fixadas por commit**; instaladas em `.claude/skills/` com
`SOURCE.md` (repo, commit, licença) e nota de adaptação.

| # | Skill | Origem · licença | Por que entra | Ajuste feito |
|---|---|---|---|---|
| 1 | `shadcn` | shadcn-ui/ui (oficial) · MIT | regras concretas para Radix + CVA + Tailwind 4: tokens semânticos, `gap-*`, formulário com `Field`, título obrigatório em diálogo | **removidas** a injeção `!npx shadcn@latest info` (executava pacote não fixado a cada carga) e o `allowed-tools` que pré-aprovava a CLI; fluxos de CLI/registry fora |
| 2 | `web-design-guidelines` | vercel-labs/agent-skills · MIT | ~100 regras checáveis de a11y, foco, formulário, URL como estado, ação destrutiva | **removido** o fetch de `command.md` não fixado (canal de injeção remota); lê a cópia vendorizada; sentence case para PT-BR |
| 3 | `tailwind-v4` | mastra-ai/mastra · Apache-2.0 | config CSS-first, tabela de renomes v3→v4 | tokens do Mastra trocados pelos locais |
| 4 | `composition-patterns` | vercel-labs · MIT | compound components, sem pilha de props booleanas, React 19 sem `forwardRef` | referências reapontadas para o `AGENTS.md` compilado |
| 5 | `frontend-design` | anthropics/skills · Apache-2.0 | escrita de interface (verbo ativo, erro que diz como resolver, vazio como convite) | partes de "hero"/"risco estético" marcadas como não aplicáveis a ferramenta B2B |
| 6 | `react-best-practices` | vercel-labs · MIT | re-render, bundle, waterfalls | regras Next.js/RSC e `client-swr-dedup` marcadas como não aplicáveis |

Avaliadas e **não instaladas**: `ui-ux-pro-max` (exige rodar ~170 KB de Python empacotado sobre 1,3 MB de
dados; viés de marketing); skills comunitárias de TanStack Query (sem mantenedor verificável — a regra
local está em `frontend-architecture`); agregadores (skills.sh, tessl) por servirem cópias defasadas.

As regras destiladas das seis viraram [`../../DESIGN.md`](../../DESIGN.md), que é a fonte do projeto.
