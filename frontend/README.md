# restaurant-hub-frontend

SPA do **Restaurant Hub** — SaaS modular de gestão de restaurantes (equipe, escala, ponto e hub de
análise). Consome a API FastAPI do backend, em [`../backend`](../backend), neste mesmo monorepo.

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

No backend real funcionam as telas de acesso, restaurante, unidades, usuários, funções, funcionários e
escala (montar, publicar, calendário, minha escala). As unidades de cada login vêm de `GET /me`: o dono
vê todas as do restaurante; gerente, RH e funcionário, só as em que atuam. As telas de recursos que o
backend ainda não expõe (configuração da escala, ponto, hub…) mostram "Recurso em desenvolvimento" com
a Stage do backend que as entrega.

## Verificar

```bash
npm run check      # typecheck + lint (fronteiras de camada) + testes com cobertura + build
```

### Validação live (contra o backend real)

Roteiros de validação de Stage em `scripts/live-smoke/` — fora do CI (exigem backend, Postgres e
navegador). Usam o Chrome instalado pelo DevTools Protocol, sem dependência nova.

1. Backend (`../backend`): Postgres do `docker compose` no ar, `make migrate` e
   `uv run python -m uvicorn restaurant_hub.main:app --host 127.0.0.1 --port 8000`.
2. Contas: um restaurante com ao menos duas unidades, dono, gerente e RH vinculados a uma só delas e
   uma funcionária com login vinculado ao próprio cadastro (criáveis pela própria SPA; todas com a
   mesma senha).
3. SPA: `VITE_USE_MOCK=false npm run dev`.
4. Rodar (PowerShell: `$env:LIVE_PASSWORD = '…'` etc.):

```bash
LIVE_PASSWORD=… LIVE_OWNER=dono@… LIVE_MANAGER=gerente@… LIVE_HR=rh@… LIVE_EMPLOYEE=func@… LIVE_LOG=docs/stages/<stage>/live-smoke-me-units.log node scripts/live-smoke/me-units.mjs
```

| Roteiro | O que confere |
|---|---|
| `me-units.mjs` | por papel: `GET /me`, login pela tela, seletor de unidade = unidades do `GET /me`, "Renomear" de função só ao alcance, "minha escala" só nas unidades do `GET /me`, nenhum 403 e console sem erro |

Variáveis opcionais: `SPA_URL`, `API_URL`, `CHROME_PATH`. Cada verificação sai como `OK`/`FALHOU`; com
`LIVE_LOG` a saída vai também para o arquivo, que o technical da Stage cita.

## O que tem

| Área | Telas | Estado |
|---|---|---|
| Acesso | login, esqueci a senha, definir senha pelo link | API real |
| Plataforma | provisionar restaurante + dono, convidar dono | API real (listagem em prévia) |
| Restaurante | unidades, usuários e acessos | API real (listagem de usuários e edição em prévia) |
| Equipe | funções de trabalho, funcionários (jornada, preferência, indisponibilidades, login, ciclo de vida) | API real |
| Escala | criar semana, editor com validações ao vivo, publicar, calendário, impressão, minha escala, auto-preenchimento | API real (configuração, e-mail e auto-preenchimento em prévia) |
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
- [`docs/stages/`](docs/stages) — levantamento, concept e technical de cada Stage

## Branches

Toda branch nasce numa worktree do monorepo, criada do checkout principal pelo script do backend
(`cd backend && python scripts/worktree-new.py <branch> --no-vscode`), que também roda o `npm ci`
aqui. Convenções de commit e de PR: as do backend
([`../backend/docs/GIT-WORKFLOW.md`](../backend/docs/GIT-WORKFLOW.md)); título de issue e PR com
`[front]` ([`../CLAUDE.md`](../CLAUDE.md)).
