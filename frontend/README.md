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

Roteiros de validação de Stage em `scripts/live-smoke/` — fora do CI e do build (exigem backend,
Postgres e o Chrome instalado). Pré-requisitos, criação das contas (inclusive a `platform_admin`) e
variáveis: [`scripts/live-smoke/README.md`](scripts/live-smoke/README.md).

```bash
LIVE_PASSWORD=… LIVE_ADMIN=… LIVE_OWNER=… LIVE_MANAGER=… LIVE_HR=… LIVE_EMPLOYEE=… npm run smoke:live -- --out <arquivo>
```

Cada verificação sai como `OK`/`FALHOU`/`PULADO`; o arquivo de `--out` é o log que o technical da
Stage cita.

## O que tem

| Área | Telas | Estado |
|---|---|---|
| Acesso | login, esqueci a senha, definir senha pelo link | API real |
| Plataforma | provisionar restaurante + dono, convidar dono | API real (listagem em prévia) |
| Restaurante | unidades, usuários e acessos | API real |
| Equipe | funções de trabalho, funcionários (jornada, preferência, indisponibilidades, login, ciclo de vida) | API real |
| Escala | criar semana, editor com validações ao vivo, publicar, calendário, impressão, minha escala, auto-preenchimento | API real |
| Estoque | saldo por unidade, entrada, perda, contagem (inclusive no celular), histórico e estorno, insumos, nota de compra pelo XML do fornecedor | API real |
| Produtos | cadastro do que o restaurante vende, com grupo e código do caixa, e a ficha técnica de cada um | API real |
| Pedidos em mesa | mesas e QR code imprimível, atendimento (abrir, lançar pelo cardápio, cancelar, encerrar), fila da cozinha no celular ou em tela fixa | API real |
| Vendas | total por dia e no mês, o dia por produto, importação por arquivo com modelo, ligação e sincronização com o Eyemobile | API real |
| Entregas | entregas do dia, saídas com a ordem das paradas e o valor somado, entregadores, link do entregador (a página que ele abre é a Stage 12.2) | API real |
| Ponto | sincronizar Control iD, previsto × realizado, pessoas do relógio, tolerâncias | API real |
| Hub | painéis por unidade e Unidade Geral | API real |
| Configurações | validações da escala, módulos, aparência, conta, sistema | — |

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
