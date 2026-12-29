---
title: ADR 0.0.0007 — Pontes locais para lacunas da API: diretório de unidades e preferência de módulos
status: accepted
date: 2026-11-09
decision: Enquanto o backend não expõe `GET /me` nem a listagem de unidades, o modo live usa um diretório de unidades guardado no navegador (alimentado ao criar unidade pela SPA ou por cadastro manual do id). Quais módulos aparecem no menu é uma preferência por restaurante, também no navegador. As duas pontes são declaradas na interface e saem quando a API cobrir.
context_stage: 1.1-spa-v1
---

# ADR 0.0.0007 — Pontes locais para lacunas da API

## Contexto

Duas coisas que a SPA precisa e a API não dá (catálogo A.9, E.1):

1. **Unidades do usuário.** Todas as rotas de equipe (e as de escala previstas) são endereçadas por
   `unit_id`. O JWT não traz unidades e não existe `GET /me` nem listagem. Nenhuma Stage prevê isso.
2. **Módulos por restaurante.** A Stage pede "configuração e customização de features". Não existe
   feature toggle por tenant no backend, nem está planejado — os módulos chegam por Step.

## Decisão

1. **`GET /me` é tratado como rota prevista** (`PLANNED.me`, lacuna). No modo mock o servidor a serve.
2. **No modo live**, quando `/me` responde `not_available`, `useWorkspace` devolve `source: 'local'` com
   as unidades do **diretório local** (`rh:unit-directory:<tenant>`), alimentado:
   - automaticamente quando o dono cria uma unidade por esta SPA (a resposta traz id e nome);
   - manualmente em Configurações → Unidades → "Adicionar unidade existente" (id + nome).
   A tela avisa que a lista é local. O backend continua decidindo o acesso: unidade registrada que o
   usuário não enxerga devolve 403 nas telas dela.
3. **Módulos**: `useModulePreferences(tenantId)` guarda no navegador quais módulos opcionais aparecem no
   menu. A tela diz que é preferência deste navegador e que esconder não é controle de acesso.
4. **Aparência** (tema, acento, densidade) também é por navegador — conforto visual, não dado do restaurante.

```
[decision:P] units-without-api — Sem `GET /me`, como o usuário do backend real chega às telas da unidade?
Escolha: diretório local de unidades, declarado na interface (P delegado — opção recomendada)
Alternativas: (a) bloquear o modo live até o backend ter a rota; (b) lista de unidades em variável de ambiente (molde); (c) campo "cole o id da unidade" em cada tela
Base: catálogo A.9 item 1 · (a) impediria usar no piloto as 27 operações que JÁ funcionam; (b) exige rebuild por restaurante e não serve a multi-tenant; (c) é o mesmo dado sem memória
Configuração candidata: nenhuma — sai quando `GET /me` existir (backend-requests §1)
Reversível: sim — a troca fica dentro de `entities/workspace/useWorkspace.ts`
```
```
[decision:P] module-toggles — Onde mora "quais módulos este restaurante usa"?
Escolha: preferência por restaurante no navegador (P delegado — opção recomendada)
Alternativas: (a) não oferecer a configuração; (b) inventar um endpoint e servir só no mock
Base: catálogo E.1 ("Módulos por tenant — não existe nem está planejado") · (b) faria a tela funcionar na demo e sumir no backend real
Configuração candidata: configuração de módulos no servidor quando existir cobrança por módulo (Step 13)
Reversível: sim — isolado em `entities/modules/preferences.ts`
```

> **Nota de 2026-12-02 (Stage 2.1, issue #9):** a ponte de unidades (§Decisão 1–2 e o fork
> `units-without-api`) saiu. O backend passou a servir `GET /me` (issue #258 dele, ADR 0.0.0026): `useWorkspace`
> lê as unidades da rota real, e `unit-directory.ts`, "Adicionar unidade existente" e "Remover da lista" foram
> removidos. A ponte de módulos (§Decisão 3) e a aparência (§Decisão 4) continuam valendo.

> **Nota de 2026-12-28 (Stage 11.1, issue #391):** "Pedidos em mesa" saiu da preferência do navegador (§Decisão 3):
> vem do servidor (`GET`/`PUT /module-settings`, Stage 13.6 do backend), porque ligá-lo abre rota pública lá.
> Os outros módulos continuam aqui até a Stage 13.3 do frontend.

## Consequências

- O modo live é utilizável hoje para identity e equipe, com um passo manual declarado.
- Outro navegador ou outro dispositivo começa com o diretório vazio: o dono recadastra o id da unidade.
  É atrito real, e é o motivo de o pedido de `GET /me` ser o primeiro da lista ao backend.
- Limpar os dados do navegador apaga diretório e preferências; nada do servidor se perde.

## Alternativas descartadas

- **Esperar o backend**: adia o uso do que já está pronto por uma rota de leitura.
- **Unidades em `VITE_*`** (molde): configuração de build para dado que é do tenant.
