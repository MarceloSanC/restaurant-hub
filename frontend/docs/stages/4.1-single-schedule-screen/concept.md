---
title: Concept — Stage 4.1 — Tela única de Escala, editável na semana
description: Escopo, decisões e verificação da Stage que troca a lista de escalas, a leitura e o editor por semana por uma tela só (o antigo calendário), editável no próprio cartão do dia
when-use: Ao mexer na tela de Escala, no editor da escala, no rascunho local ou na cópia da semana anterior
status: done
stage_id: 4.1-single-schedule-screen
issue_id: 15
created_at: 2026-12-13
updated_at: 2026-12-13
---

# Concept — Stage 4.1 — Tela única de Escala

## 1. Escopo

Pedido do sponsor (2026-12-13): a tela de escalas "é praticamente inútil por não ser muito usual";
cada semana abria telas diferentes e desconexas; voltar à semana passada para conferir fazia perder o
que estava sendo montado. Pediu: uma tela só — o calendário, com o nome **Escala** —, montagem com o
mínimo de cliques, "Adicionar turno" no fim do cartão do dia, "Adicionar função" (no lugar de
"Adicionar demanda") seguindo para a escolha do funcionário, e **copiar a semana anterior**.

### Dentro
- `/u/:unitId/escala`: dia / semana / mês. Quem tem `manage_schedule` edita nas visões de dia e de
  semana; o mês é visão geral (clique no dia abre o dia). RH e funcionário com leitura veem a leitura.
- Saem `SchedulesPage`, `ScheduleDetailPage`, `ScheduleEditorPage`, `CreateScheduleDialog`, o painel de
  escalas anteriores e o aviso de "sair sem publicar". `/escalas…` e `/calendario` redirecionam.
- Fica a folha de impressão, agora em `/u/:unitId/escala/:scheduleId/imprimir`.

### Fora
- Mudança no backend: a escala continua sem rascunho no servidor (salvar = publicar, ADR 4.1.0001 do
  backend). As 7 rotas da Stage 4.5 seguem as mesmas.

## 2. Comportamento

| Ação | Antes | Agora |
|---|---|---|
| Montar uma semana nova | Escalas → "Criar escala da semana" → escolher a semana → editor (outra tela) | Na Escala, clicar "Adicionar turno" no dia: a escala é criada no mesmo clique |
| Turno → função → pessoa | 3 cliques de abertura + 3 de confirmação | o diálogo de cada passo abre o seguinte ao confirmar |
| Conferir a semana passada | painel lateral só-leitura dentro do editor | "Período anterior" — e voltar mantém o pendente |
| Reaproveitar a semana passada | não existia | "Copiar semana anterior" |

## 3. Decisões

```
[decision:P] draft-local — Onde fica o que está sendo montado, se o backend não tem rascunho?
Escolha: lote pendente guardado por USUÁRIO e escala neste navegador (`rh:schedule-draft:<user>:<id>`), válido só para a versão em que nasceu (P delegado — opção recomendada)
Alternativas: (a) só em memória, com aviso ao sair (como antes — é o que o sponsor apontou como problema); (b) pedir rascunho ao backend
Base: ADR 4.1.0001 do backend ("every saved change is the live schedule"); (b) é mudança de decisão do backend, fora desta Stage
Configuração candidata: rascunho no servidor, se o piloto pedir montar em dois computadores
Reversível: sim — isolado em `editor/draft.ts`
```
```
[decision:C] stale-draft — Rascunho de uma versão que outra pessoa já publicou
Escolha: descartado COM AVISO — ao abrir, ou quando a releitura traz a versão nova; o rascunho nunca é regravado com outra versão. Exceção: "recarregar e reaplicar", escolhido pela gerente no conflito de versão · Alternativas: reaplicar sobre a versão nova em silêncio
Degrau (C): 1 — já ratificado: o conflito de versão no publicar oferece "recarregar e reaplicar" com a gerente vendo; reaplicar sem ela ver contraria isso
Reversível: sim
```
```
[decision:P] copy-scope — O que "copiar a semana anterior" leva
Escolha: turnos (exatamente 7 dias depois — mesmo dia da semana e horário —, com intervalo; o que cair fora do período do destino fica de fora), funções e quantidades, pessoas ATIVAS (com "conta para a carga" e intervalo próprio); entra como lote pendente, nada é publicado (P delegado — opção recomendada)
Alternativas: copiar só turnos e funções; publicar direto
Base: pedido do sponsor ("copia os horários e funcionários"); publicar direto pularia a avaliação de avisos e bloqueios
Fica de fora: turno que já existe no destino com o mesmo início e fim, função que saiu do catálogo, pessoa desligada
```
```
[decision:C] pending-action — Como o primeiro clique numa semana sem escala continua depois de criá-la
Escolha: a ação fica no estado do `ScheduleWorkspace` (que continua montado) e chega ao editor por prop
Alternativas: na URL (`?acao=`) — descartada: o React Router 7 aplica navegação em `startTransition` e a resposta do calendário às vezes montava o editor antes; o teste pegou a corrida sob carga
Degrau (C): 5 — a mais simples que é determinística
```
```
[decision:C] misaligned-week — Semana da tela que cruza duas escalas (início de semana mudou depois)
Escolha: a semana fica em leitura, com aviso; a visão de dia continua editável · Alternativas: editar mesmo assim (geraria turno fora do período, recusado pelo servidor)
Degrau (C): 2 — fail-closed: não oferecer o que o servidor vai recusar
```

## 4. Verificação (2026-12-13)

- `npm run check`: 92 arquivos de teste, 1.751 testes, cobertura de linhas 98,4%, build ok.
- Testes da tela nova contra o mock: fluxo turno → função → funcionário encadeado, rascunho ao trocar
  de semana e ao descartar, criação no primeiro clique, cópia em semana vazia e em semana já começada
  (sem duplicar turno), conflito de versão, recusas do servidor, RH só lendo, semana desalinhada.
- Chrome real (modo demonstração, 1360 px): semana atual e semana vazia; o primeiro "Adicionar turno"
  criou a escala e abriu os diálogos em sequência; 0 erros de console.
- `/code-review` (médio) no diff: 4 achados importantes, todos corrigidos — cópia com deslocamento
  errado quando o início de semana muda; rascunho visível a outro usuário no mesmo computador;
  rascunho regravado com a versão nova depois de outra pessoa publicar; criação em semana desalinhada
  com erro genérico. Corrigidos também 3 menores (erro duplicado na cópia, mensagem de semana anterior
  vazia, links antigos de impressão e do Ponto). Ficaram registrados, sem conserto: o diálogo encadeado
  fecha e reabre enquanto o servidor avalia (~250 ms); duas abas na mesma escala gravam o mesmo
  rascunho (a última vence).
- **Não verificado:** contra o backend real (modo live só por teste com o modo simulado); celular.
