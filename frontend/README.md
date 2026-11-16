# restaurant-hub-frontend

SPA do **Restaurant Hub** — SaaS modular de gestão de restaurantes (equipe, escala, ponto e hub de
análise). Consome a API FastAPI do repositório [`restaurant-hub`](../restaurant-hub).

React 19 · TypeScript (strict) · Vite 8 · Tailwind CSS 4 · TanStack Query 5 · React Router 7 ·
Radix UI + CVA · Recharts · Vitest + Testing Library.

## Rodar

```bash
npm ci
npm run dev        # http://localhost:5173
```

Em desenvolvimento a SPA sobe no **modo demonstração**: um servidor em memória faz o papel do backend,
com um restaurante piloto, 2 unidades, equipe e 4 semanas de escala. A tela de login lista as contas
de demonstração (admin da plataforma, dono, gerente, RH e funcionária). Tudo o que você altera fica no
navegador; "Restaurar dados de demonstração" está em Configurações → Sistema.

Para falar com o backend real, crie `.env.local`:

```ini
VITE_USE_MOCK=false
VITE_API_BASE_URL=http://localhost:8000
```

No backend real funcionam as telas de acesso, restaurante, unidades, usuários, funções e funcionários.
As telas de recursos que o backend ainda não expõe (escala, ponto, hub…) mostram "Recurso em
desenvolvimento" com a Stage do backend que as entrega. O backend não tem listagem de unidades ainda:
cadastre a unidade em Configurações → Unidades (ver `docs/adr/0_0_0007-local-bridges-for-api-gaps.md`).

## Verificar

```bash
npm run check      # typecheck + lint (fronteiras de camada) + testes com cobertura + build
```

## O que tem

| Área | Telas | Estado |
|---|---|---|
| Acesso | login, esqueci a senha, definir senha pelo link | API real |
| Plataforma | provisionar restaurante + dono, convidar dono | API real (listagem em prévia) |
| Restaurante | unidades, usuários e acessos | API real (listagens e edição em prévia) |
| Equipe | funções de trabalho, funcionários (jornada, preferência, indisponibilidades, login, ciclo de vida) | API real |
| Escala | criar semana, editor com validações ao vivo, publicar, calendário, impressão, minha escala, auto-preenchimento | prévia |
| Ponto | sincronizar Control iD, previsto × realizado, tolerâncias | prévia |
| Hub | painéis por unidade e Unidade Geral | prévia |
| Configurações | validações da escala, módulos, aparência, conta, sistema | — |
| Módulos futuros | estoque, caixa, pedidos em mesa, delivery, assinatura | descritos |

"Prévia" = a tela segue o contrato previsto e roda contra o mock; o backend ainda não tem a rota.

## Documentação

- [`CLAUDE.md`](CLAUDE.md) — contexto para agentes e comandos
- [`docs/LAYOUT.md`](docs/LAYOUT.md) — camadas, regras de import, onde cada coisa vai
- [`docs/DESIGN.md`](docs/DESIGN.md) — regras de interface
- [`docs/roadmap.md`](docs/roadmap.md) — estado por Step de produto
- [`docs/backend-requests.md`](docs/backend-requests.md) — lacunas da API e contratos assumidos
- [`docs/adr/`](docs/adr) — decisões de arquitetura
- [`docs/stages/1.1-spa-v1/`](docs/stages/1.1-spa-v1) — levantamento, concept e technical da Stage

## Branches

Toda branch nasce numa worktree: `node scripts/worktree-new.mjs feat/<issue>-<N-M>-<slug>`.
Convenções de commit e de PR: as do backend (`../restaurant-hub/docs/GIT-WORKFLOW.md`).
