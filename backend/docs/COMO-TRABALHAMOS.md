# Como trabalhamos — do card ao PR

> Substitui o `PIPELINE.md`, os prompts de sessão (`PROMPT-stage/issue/step-single-session*.md`,
> `PROMPT-orchestrator-autonomous.md`) e o `RUNBOOK-STAGE-LIFECYCLE.md`, arquivados em
> `docs/_arquivo/processo/` ([ADR 0.0.0027](adr/0_0_0027-adopt-the-economic-harness-arm.md)).
> É o braço econômico do A/B de harness, trazido do food-intel. A triagem N0/N1/N2 segue o
> `PROTOCOLO-DESENVOLVIMENTO.md` do project-orchestrator.

Uma sessão, uma tarefa (Stage do roadmap ou issue avulsa), uma worktree, um PR.

## 1. Triagem: o tamanho do processo segue o tamanho da mudança

Leia a issue e a linha da Stage no `docs/roadmap.md` (procure pelo número, não leia o arquivo
inteiro). Classifique:

| Nível | Quando | O que produz |
|---|---|---|
| **N0** | Nenhum gatilho de N2 e a mudança cabe numa frase | Teste que reproduz → correção → `make check` → PR |
| **N1** | Nenhum gatilho de N2, mas várias partes | N0 + **spec curta no corpo da issue**: arquivos, interfaces, fora de escopo, como verificar, plano de Tasks com o nível de teste de cada uma (§4) |
| **N2** | Algum gatilho | N1 + **ADR curto** ([`docs/templates/adr.md`](templates/adr.md), até 2 páginas) com a decisão e a base dela |

**Gatilhos de N2** (basta um): toca `domain/`; cria bounded context; schema ou migration;
contrato da API HTTP; regra de acesso ou de tenant (mapa de permissões, guarda de escopo,
de onde vem o restaurante); regra de camada (`docs/LAYOUT.md`, `.importlinter`); dependência
nova; mais de um bounded context. Se uma N0/N1 encostar num gatilho no meio do caminho, suba de
nível.

Não há `concept.md`, `technical.md`, checkpoints, plano de gates, auditoria de testes nem sessão
de auditoria. As pastas de `docs/stages/` são histórico das Stages feitas até a issue #279.

## 2. Antes de escrever código: o que já existe

1. **Procure antes de criar.** Para cada função, regra, port, adapter ou query que a tarefa pede,
   busque em `src/` por nome e por conceito (`grep -rn "<termo>" src/`). Se já existe algo que faz
   o mesmo, **reuse ou estenda**. Duas implementações da mesma regra é defeito.
2. **Resolva com evidência antes de perguntar** (skill `evidence-resolution`): convenção, padrão
   do projeto, decisão já tomada, CLT/LGPD, segurança e comportamento de biblioteca se acham nos
   docs, no código, nos ADRs ou na fonte primária. Ao humano só vai pergunta de **preferência ou
   negócio** (§6).
3. **Leia sob demanda, só o que a tarefa toca:**

| Se a tarefa… | Leia |
|---|---|
| cria arquivo, módulo ou import novo | `docs/LAYOUT.md` (a seção que importa) |
| toca regra de domínio de um bounded context que tem pasta em `docs/domain/` | `docs/domain/<bc>/` (a seção que importa) |
| mexe numa decisão registrada | o ADR dela: `grep -l "bounded_context: <bc>" docs/adr/*.md` e abra só os que tratam do assunto |
| depende de outra Stage | a pasta dela em `docs/stages/` (só a parte que restringe esta) |
| precisa do porquê do produto | `docs/overview.md` (a seção que importa) |
| precisa de convenção de git | o resumo no `CLAUDE.md`; o detalhe em `docs/GIT-WORKFLOW.md` e `docs/CONVENTIONS.md` |

Não leia o `roadmap.md` inteiro, nem todas as ADRs do BC, nem `docs/_arquivo/`.

## 3. Preparação

- Issue aberta e com escopo claro (se não, escreva o escopo nela). Dependências da Stage em `done`.
- Worktree própria, saindo de `develop`, criada do checkout principal (em `backend/` dele):
  `python scripts/worktree-new.py <branch> --no-vscode`. É a worktree do monorepo inteiro
  (`backend/` e `frontend/`); ela ganha portas próprias no `.env` do backend e o `npm ci` do
  frontend. Suba o banco dela antes do primeiro teste de integração:
  `docker compose up -d --wait postgres` (em `backend/` da worktree). Não use o Postgres de outra
  frente.
- Conflito com frente em voo: `git worktree list` e `gh pr list --state open`. Se outra branch
  mexe nos mesmos arquivos ou disputa o mesmo Postgres, pare e avise.

## 4. Execução

- Uma Task = um commit, uma mudança lógica, um escopo:
  `<tipo>(<escopo>): <descrição em português> [<N.M>/task-NN]` (Stage) ou `[#<issue>/task-NN]`
  (issue avulsa), com `Refs #<issue>` no rodapé. O hook `commit-msg` confere.
- Teste junto com o código (unit para domínio/application com fakes, integration para adapter,
  contrato quando fake e real implementam o mesmo port).
- **Nível de teste por Task** (o menor que basta):
  - `adiada → Task NN`: só o hook do commit (ruff + mypy + import-linter). Padrão quando nenhuma
    Task seguinte se apoia num comportamento ainda não testado.
  - `make check-fast TESTS="<arquivos ou pastas>"`: checks estáticos + os testes da fatia, sem
    cobertura, quando a próxima Task se apoia neles. Fatia com integração precisa do Postgres da
    worktree no ar.
  - `make check` no meio: só com justificativa escrita (por que a quebra longe da fatia não pode
    esperar o fim).
- Task que toca módulo da corrida de mutação (`[tool.mutmut] only_mutate` no `pyproject.toml`):
  o job noturno `mutation.yml` mede; para medir antes do merge, `gh workflow run mutation.yml
  --ref <branch>`.
- Decisão reversível e ancorada em convenção: decida, registre no corpo do commit e siga.

## 5. Fechamento

1. `make check` **uma vez**, depois da última Task (de novo só se entrar commit de código depois).
   Ele já barra cobertura abaixo de 90% em `src/` e no tooling.
2. Fluxo exercitado pelo entrypoint real (a API, com `make run` na `APP_PORT` da worktree) quando a
   tarefa tem superfície de runtime.
3. `docs/roadmap.md`: status da Stage ou issue + `updated_at`, no mesmo PR.
4. `/code-review` no diff antes de abrir o PR; corrija o que for real.
5. `git fetch origin && git rebase origin/develop`, confira `git log origin/develop..HEAD` (sem
   carona de outro escopo), push e `gh pr create --base develop` (template do repo). Merge commit,
   só quando o humano pedir, com CI verde e a branch contendo o head atual de `origin/develop`.

## 6. Quando parar e perguntar

**Pergunte** (`AskUserQuestion`, 2–4 opções, uma recomendada, `header` começando com `P:`, que o
hook `triage_gate` cobra) só quando:
- a decisão muda contrato, fronteira da tarefa ou critério de aceite **e** a resposta não está
  nos docs, no código nem numa fonte primária;
- a decisão é irreversível ou cara (formato persistido, contrato externo, shape de port);
- a tarefa exige tocar arquivo fora do escopo combinado;
- há contradição entre roadmap, ADR, issue e código (aponte as fontes; não resolva sozinho).

**Não pergunte**: o que a convenção, o LAYOUT, uma skill ou um ADR já respondem; decisão já
fechada na issue ou no roadmap; detalhe reversível (nome local, ordem de import).
