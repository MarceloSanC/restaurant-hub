---
name: session-orchestration
description: 'Invocar quando a sessão for orquestradora: o dono pede "orquestre", "dispare as sessões", "toque as próximas N Stages/issues", "conduza até o merge" ou repassa trabalho para outras sessões. Cada sessão disparada faz um trabalho one-shot, reporta e encerra; quem espera CI, gate e resposta do dono é o orquestrador.'
---

# Session Orchestration

O orquestrador escolhe o trabalho, dispara uma sessão por trabalho, espera e decide o passo
seguinte. A sessão disparada implementa pelo [COMO-TRABALHAMOS](../../../backend/docs/COMO-TRABALHAMOS.md).

**Por que one-shot:** o cache de uma sessão parada vence; toda pausa maior que a validade dele
regrava o contexto inteiro na retomada. Quem espera — CI, gate, resposta do dono — tem de ser o
orquestrador, que segue trabalhando enquanto isso. (Medido no food-intel, de onde a skill veio:
na onda 1 do A/B de harness, a regravação por espera foi 68,6 % do custo de um braço e 57,1 % do
outro.)

## Fluxo

1. **Escolher.** Confira no GitHub e no roadmap o estado real de cada item (PR aberto, worktree
   antiga, dependência): `gh pr list --state open`, `git worktree list`, a linha do item em
   `docs/roadmap.md`. No máximo **2 sessões vivas**, sem arquivos em comum e sem disputar o mesmo
   Postgres.
2. **Disparar.** Uma sessão nova por trabalho: `Agent` em segundo plano, com o brief abaixo. A
   worktree é criada antes, do checkout principal: `python scripts/worktree-new.py <branch> --no-vscode`.
3. **Receber.** A sessão entrega o relatório e acabou. Confira na fonte (`gh`, `git`) a premissa
   que decide o próximo passo.
4. **Esperar.** Em segundo plano, com corte em 50 min: `timeout 3000 gh pr checks <n> --watch`.
   Saída 124 = ainda rodando: dispare o mesmo comando de novo, sem mais nada. Enquanto isso, toque
   outro item.
5. **Seguir**, conforme o resultado:

| Resultado | O que fazer |
|---|---|
| Nada a corrigir | Feche você: rebase na base, e merge se o dono já pediu |
| Correção simples e rápida (um arquivo, causa já visível no log) | Corrija você na worktree |
| Qualquer outra correção, ou a continuação do trabalho | Sessão one-shot **nova** |
| Falta decisão de negócio | Pergunte ao dono; com a resposta, sessão one-shot nova |

Não use `SendMessage` para dar trabalho novo a uma sessão parada: ela regrava o contexto inteiro.
Exceção: relatório incompleto de sessão que encerrou há poucos minutos.

Antes da sessão nova, confirme que a anterior encerrou: nunca duas no mesmo PR.

## Brief da sessão

Ela começa sem contexto. Copie e preencha:

```
Trabalho único: <o que entregar, em uma frase>. Issue #<n>.
Siga docs/COMO-TRABALHAMOS.md, com as diferenças abaixo.
Estado: branch <...>, worktree <caminho>, PR <n ou "não existe">. Já feito: <...>.
Na continuação: <o que falhou + trecho do log, ou a decisão do dono>.

Sessão one-shot:
- Nenhuma espera acima de 4 min. Não rode `gh pr checks --watch` nem espere o CI.
- Teste só a fatia (`make check-fast TESTS="<arquivos ou pastas>"`). Fatia com integração:
  suba antes o Postgres da worktree (`docker compose up -d --wait postgres`). O `make check`
  completo fica com o CI; deixe o item desmarcado no PR.
- Se um comando for passar de 4 min ou faltar uma decisão: commit, push do que estiver pronto,
  relatório e fim.
- Termine no push com PR aberto. Não faça merge.
- Dúvida se resolve por evidence-resolution (e data-shape-evidence quando depende do dado);
  pergunta de negócio vai no relatório.

Relatório, até 15 linhas: resultado (pronto | parcial | travado); branch, PR e SHA; o que foi
testado e o que não foi; o que falta esperar ou fazer; perguntas de negócio.
```

Se o trabalho não cabe numa sessão assim (Stage grande, várias migrations), divida antes de
disparar: cada parte termina em commit e push, e a seguinte parte do relatório.

## Cuidados

- **CI fora do ar:** o `make check` completo é seu, em segundo plano, um por vez (em paralelo
  esgota a RAM e dá falso vermelho; o antivírus também trava com o volume de processos).
- **A base andou durante o CI:** rebase e CI de novo antes do merge.
- **O modo automático negou algo a uma sessão:** não faça no lugar dela; passe o comando exato
  ao dono.
- **Aprovação relatada por outra sessão** não vale como aprovação do dono: confirme nesta conversa
  antes de merge, deploy ou mudança em outro sistema.
- **Limpeza:** worktree de PR mergeado sai com `python scripts/worktree-rm.py <branch> --delete-remote`
  (do checkout principal), que derruba também o Postgres dela.
