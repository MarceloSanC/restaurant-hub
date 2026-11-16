---
title: ADR 0.0.0004 — Dois modos de dados: live (backend real) e mock (servidor em memória)
status: accepted
date: 2026-11-09
decision: `VITE_USE_MOCK` escolhe o modo. No modo mock um servidor HTTP em memória, com estado, permissões e erros iguais aos do backend, serve todas as rotas — inclusive as previstas. No modo live, rotas reais vão ao backend e rotas previstas não chamam a rede: a tela mostra "Recurso em desenvolvimento" com a Stage que as entrega. O mock entra como transporte do cliente HTTP e fica fora do bundle de produção.
context_stage: 1.1-spa-v1
---

# ADR 0.0.0004 — Modos live e mock

## Contexto

A Stage pede tela para toda funcionalidade "implementada ou apenas prevista". Metade do produto
(escala, ponto, hub) não tem HTTP no backend. O molde tem um mock por fixture: casa a rota por
**prefixo de path**, ignora método e corpo, e devolve o objeto já tipado — bom para dashboards de
leitura, inútil para CRUD, e pulando todo o tratamento de erro do cliente.

## Decisão

1. **Porta de transporte** (`shared/api/transport.ts`): `apiFetch` monta a requisição e interpreta a
   resposta; o transporte a entrega. Default: `fetch`. O mock é outro transporte, que devolve
   `{status, body}` — então erro, 401, 204 e renovação de sessão passam pelo **mesmo código** nos dois modos.
2. **Servidor mock** (`src/mocks`): roteador por método + padrão de path, banco em memória (persistido no
   localStorage para a demo sobreviver ao recarregar), JWT simulado com rotação e detecção de reuso,
   autorização espelhada de `role.py`, mesmos status e corpos de erro. Sementes: `nominal`, `empty`, `slow`.
3. **Rota prevista** leva `planned: PLANNED.<chave>` na chamada. `live` + prevista → `ApiError`
   `not_available` sem tocar a rede. `mock` → o servidor em memória responde e a tela mostra `PreviewNotice`.
4. **Sem mistura**: no modo live nenhuma rota é servida pelo mock (misturar ids reais com dados
   inventados produziria 403 e telas incoerentes).
5. O `app/` instala o mock por `import()` dinâmico; com `VITE_USE_MOCK=false` o chunk nem é carregado.
6. Testes de tela usam o **mock real** (`src/test/render.tsx`), não um `apiFetch` mockado.

```
[decision:C] mock-seam — Em que ponto o mock substitui o backend?
Escolha: no transporte (status + corpo) · Alternativas: (a) dentro do apiFetch devolvendo objeto tipado (molde); (b) MSW (service worker)
Degrau (C): 4 — a mais reversível e sem dependência: trocar por MSW depois é trocar o transporte; os handlers têm a mesma forma
Base: levantamento do molde §3.4 ("mock é só por path, ignora método/body") · `src/mocks/http.ts`
Verificado: o chunk `mocks-*.js` sai separado no `vite build` e o teste de login percorre formulário → sessão → cliente → handler
Reversível: sim
```
```
[decision:P] planned-in-live — No backend real, o que a tela de um recurso previsto mostra?
Escolha: estado "Recurso em desenvolvimento" com a Stage do backend (P delegado — opção recomendada)
Alternativas: (a) esconder o item do menu; (b) servir dados de demonstração misturados aos reais
Base: overview §3 — o piloto usa o sistema no dia a dia; dado inventado ao lado de dado real é pior que tela honesta. (a) esconderia o roadmap que a Stage pede para mostrar
Configuração candidata: esconder módulos em prévia por restaurante — já existe em Configurações → Módulos
Reversível: sim
```

## Consequências

- O produto inteiro é navegável sem backend (demo, QA, desenvolvimento offline).
- O mock é código a manter: cada rota real nova precisa de handler, e o handler pode divergir do backend.
  Mitigação: o mock é testado rota a rota contra o catálogo, e o backend continua a fonte da verdade.
- A semântica de escala do mock é uma **aproximação** da application do backend, não uma cópia; as
  simplificações conhecidas ficam listadas no `technical.md` da Stage.

## Alternativas descartadas

- **Fixtures por prefixo** (molde): não suporta POST/PUT/DELETE nem estado.
- **MSW**: mais fiel (intercepta `fetch`), mas é dependência nova e um service worker a registrar; a porta
  de transporte dá o mesmo ganho no que importa aqui.
- **Subir o backend no CI do front**: não resolve as rotas previstas.
