---
title: Domínio hub/panels — os painéis da operação (teoria canônica)
description: Camada teórica do BC hub — o que cada painel mede, o que é desconhecido e como aparece, a Unidade Geral, o fuso de cada unidade e o acesso
when-use: Consultar antes de criar ou mudar um painel do hub, de somar unidades, ou de decidir o que mostrar quando falta escala ou ponto
keywords: [domain, hub, panels, painel, cobertura, horas, extras, previsto-realizado, desconhecido, unidade-geral, fuso]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
bounded_context: hub
subdomain: panels
references:
  - ../scheduling/shift-scheduling.md
  - ../timeclock/attendance.md
  - ../../adr/4_1_0001-every-saved-change-is-the-live-schedule.md
  - ../../adr/4_1_0005-unit-timezone-owned-by-identity.md
  - ../../adr/4_1_0006-termination-reconciled-on-read-and-guarded-delete-by-reverse-port.md
  - ../../adr/8_1_0001-the-hub-stores-nothing-and-reads-four-neighbours.md
  - ../../adr/8_2_0001-view-hub-per-unit-and-the-general-unit-is-what-the-actor-sees.md
---

# Domínio hub/panels — os painéis da operação

## 1. Propósito e limites

Responder a quem dirige: a escala cobre o que se pediu, as pessoas cumprem o previsto, quanto se usa
de extra. O hub **só lê**, não guarda nada, e não refaz conta de vizinho
([ADR 8.1.0001](../../adr/8_1_0001-the-hub-stores-nothing-and-reads-four-neighbours.md)): as horas da
alocação são da escala, e a conciliação é do ponto. Sem dinheiro, sem faturamento e sem estoque.

## 2. Desconhecido não é zero

| O que falta | Como aparece |
|---|---|
| Dia sem escala (salvar é publicar, [ADR 4.1.0001](../../adr/4_1_0001-every-saved-change-is-the-live-schedule.md)) | cobertura e horas do dia nulas, e o dia entra em `days_without_schedule` |
| Nenhum dia com escala no período | escalado, período extra e carga da pessoa nulos |
| Relógio que não existe, nunca lido ou sem cobertura | turno `pending`, horas nulas; **nunca falta** |
| Turno com batida esquecida ou ainda não coberto | fora do realizado **e** do previsto que se compara com ele, contado em `unknown_shifts` ([attendance.md](../timeclock/attendance.md) §9.1) |

Zero só aparece quando se sabe que é zero: o dia com escala e sem vaga, ou a falta confirmada.

## 3. O que cada painel mede

- **Cobertura** (dia × unidade): vagas pedidas e preenchidas. Gente a mais numa vaga não cobre a falta
  em outra. A vaga de quem foi desligado está descoberta
  ([ADR 4.1.0006](../../adr/4_1_0006-termination-reconciled-on-read-and-guarded-delete-by-reverse-port.md)).
- **Uso de extras** (dia × unidade): os minutos escalados em três partes que não se repetem: jornada
  fixa dentro da carga, **período extra** de quem tem jornada fixa (não conta para a carga) e quem
  trabalha **sob demanda**.
- **Horas por pessoa**: o escalado contra a carga, e o realizado contra o previsto dos **mesmos**
  turnos. A carga é a semanal, proporcional aos dias com escala: contar os dias ainda sem escala
  faria todos parecerem com folga. O trabalho fora da escala vai à parte. Quem é sob demanda só
  aparece se foi escalado ou bateu ponto.
- **Ponto** (dia × unidade): quantas linhas há em cada situação do ponto. O trabalho sem escala conta
  como `unscheduled` mesmo em dia sem escala nenhuma; a cobertura nula do dia diz qual é o caso.

Só entra quem está ativo.

## 4. Unidade Geral

É o conjunto das unidades que a pessoa enxerga, e a resposta diz quais entraram. Não é unidade, não tem
registro e nunca é média: as linhas vêm por unidade, e quem mostra soma. A pessoa que trabalha em duas
tem uma linha em cada, porque o registro é da unidade.

**Cada unidade conta os dias no próprio fuso**
([ADR 4.1.0005](../../adr/4_1_0005-unit-timezone-owned-by-identity.md)): somar o "dia 5" de São Paulo e o de
Manaus é somar dois dias de trabalho, não o mesmo intervalo de tempo.

## 5. Acesso

`view_hub`, por unidade: dono e gerente
([ADR 8.2.0001](../../adr/8_2_0001-view-hub-per-unit-and-the-general-unit-is-what-the-actor-sees.md)).
