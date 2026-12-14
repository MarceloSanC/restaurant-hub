<!--
Título no formato do commit: <tipo>(<escopo>): <descrição em português>
O escopo é o BC/módulo, nunca a Stage. Ver docs/CONVENTIONS.md §4.
-->

Closes #<num-issue>

## Resumo

<!-- 1–2 frases: o que mudou e por quê. Nível da entrega: N0, N1 ou N2 (docs/COMO-TRABALHAMOS.md). -->

## Checklist

- [ ] `make check` verde localmente (lint + format + typecheck + layout + imports + lock + testes com cobertura ≥ 90%)
- [ ] Testes de integração e e2e rodados contra o Postgres da worktree, se tocou migration, `adapters/out/` ou rota
- [ ] `roadmap.md` atualizado neste PR (status da Stage ou issue + `updated_at`), se a entrega tem linha lá
- [ ] N2: decisão registrada em ADR curto (`docs/adr/`), com a base
- [ ] `/code-review` rodado no diff e o que era real corrigido

## Como testar

```bash
make check
```
