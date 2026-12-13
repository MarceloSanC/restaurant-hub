---
title: ADR 0.0.0006 — Sessão: tokens no localStorage e renovação single-flight entre abas
status: accepted
date: 2026-11-09
decision: A sessão (access + refresh) fica no localStorage, compartilhada entre abas. A renovação é serializada — um Promise por aba e um Web Lock entre abas, com releitura do storage ao obter o lock — porque o backend trata refresh reapresentado como roubo e revoga todas as sessões do usuário. O cliente HTTP renova uma vez no 401 e repete; a UI espelha o mapa papel → permissão só para esconder o que daria 403.
context_stage: 1.1-spa-v1
---

# ADR 0.0.0006 — Sessão e renovação single-flight

## Contexto

Do backend (catálogo A.2, ADRs 2.2.0001 e 2.4.0003 de lá):

- access JWT de 15 min; refresh opaco de 14 dias **no corpo JSON** — não há cookie httpOnly;
- o refresh **rotaciona** a cada uso, e reapresentar um refresh já usado (ou duas rotações concorrentes do
  mesmo) **revoga todas as sessões do usuário** e responde 401;
- o JWT traz `sub`, `role`, `tenant_id`, `sid`, `exp` — não traz unidades nem e-mail;
- 401 tem corpo constante: a causa fica só no log do servidor.

Duas abas abertas, cada uma renovando por conta própria, deslogariam o usuário em todos os dispositivos.

## Decisão

1. **Armazenamento**: `localStorage` (chave `rh:session`), lido a cada requisição — todas as abas veem o
   mesmo par. Evento `storage` sincroniza login/logout entre abas.
2. **Single-flight** (`entities/session/refresh.ts`): dentro da aba, um `Promise` compartilhado; entre abas,
   `navigator.locks.request('rh:session-refresh')`. Quem obtém o lock **relê** o storage: se o refresh
   mudou desde a chamada, outra aba já rotacionou — adota o par novo sem chamar o servidor.
3. **401 numa rota autenticada** → renova uma vez → repete a requisição; se ainda 401, encerra a sessão.
   Erro de rede na renovação **não** desloga.
4. **Renovação proativa** 60 s antes do access expirar.
5. **Claims** são decodificados sem verificar assinatura, só para montar a UI.
6. **Mapa papel → permissão** (`entities/session/access.ts`) espelha `role.py` + ADR 4.1.0004 do backend.
   Esconde o que o papel não pode; todo 403 continua tratado.
7. `/auth/refresh` só é chamado de `refresh.ts`.

```
[decision:E] refresh-concurrency — A SPA pode renovar a sessão em paralelo (várias abas/requisições)?
Escolha: não — single-flight por aba e entre abas · Alternativas: renovar por requisição
Base: restaurant-hub `identity/application/use_cases/refresh_session.py` › `RefreshSessionUseCase.execute` — nos dois ramos de reuso chama `self._sessions.revoke_all_for_user(session.user_id, now)` e levanta `RefreshTokenReuseError` (lido em 2026-11-16); ADR 2.6.0002 do backend: "SessionRepository.revoke reports whether it revoked so that a concurrent rotation loser is treated as reuse"
Verificado: sustenta — o mock reproduz a regra e o teste da entity exige exatamente 1 chamada a `/auth/refresh` sob concorrência (Task 28)
Reversível: sim
```
```
[decision:C] token-storage — Onde guardar o refresh token, se o backend não oferece cookie httpOnly?
Escolha: localStorage compartilhado · Alternativas: (a) só em memória (perde a sessão ao recarregar e não compartilha entre abas → cada aba faria login e as rotações colidiriam); (b) sessionStorage (por aba → refresh por aba → reuso)
Degrau (C): 2 — fail-closed para autenticação: (a) e (b) levam a refresh por aba, que dispara a revogação total; com par único a rotação legítima invalida um token vazado
Base: catálogo A.2 ("Transportado no corpo JSON … A SPA escolhe onde guardar") · OWASP ASVS 4.0.3 V3.2.3: "Verify the application only stores session tokens in the browser using secure methods such as appropriately secured cookies (see section 3.4) or HTML 5 session storage" (raw da tag v4.0.3, `0x12-V3-Session-management.md`)
Verificado: parcial — o requisito do ASVS V3.2.3 NÃO é plenamente atendido (localStorage é legível por script). Mitigações: sem `dangerouslySetInnerHTML`, CSP no deploy (Step 6), access de 15 min, rotação e revogação no servidor. A correção de raiz está em docs/backend-requests.md §6 (refresh em cookie httpOnly + SameSite)
Configuração candidata: transporte do refresh por cookie quando o backend oferecer · Reversível: sim (isolado em `tokens.ts`)
```

## Consequências

- Abrir várias abas é seguro; o usuário não é deslogado por concorrência.
- A sessão sobrevive a recarregar a página e dura enquanto houver atividade (14 dias deslizantes).
- **Risco aceito e declarado**: XSS leria o refresh token. É a dívida de segurança mais relevante do
  front e depende do backend para ser quitada.
- Revogação no servidor (logout, desligamento) só derruba o access em até 15 min (decisão do backend,
  kickoff #13); a UI não promete corte imediato.
- `navigator.locks` ausente (navegador antigo) → cai no single-flight por aba.

## Alternativas descartadas

- **BroadcastChannel com eleição de líder**: mais código para o que o Web Locks já resolve.
- **Refresh só no 401** (sem proativo): funciona, mas toda primeira ação após 15 min paga uma ida extra.
