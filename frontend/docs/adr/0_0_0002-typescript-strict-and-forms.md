---
title: ADR 0.0.0002 — TypeScript strict e formulários com react-hook-form + zod
status: accepted
date: 2026-11-09
decision: O projeto compila com `strict` e `noUncheckedIndexedAccess`. Formulários usam react-hook-form com schema zod, e a validação do cliente replica os limites do backend porque o 422 de schema do servidor é constante e não identifica o campo.
context_stage: 1.1-spa-v1
---

# ADR 0.0.0002 — TypeScript strict e formulários

## Contexto

O molde documenta "TypeScript strict", mas o `tsconfig.app.json` dele não liga `strict`. E não tem
formulário além do login stub — este app é CRUD: ~25 formulários, vários com validação cruzada.
Do lado do servidor (catálogo A.1, A.7, A.9): o 422 de schema devolve sempre
`{"detail":"requisição inválida","type":"validation_error"}`; não há teto de tamanho em nomes; não há
política de senha; alguns extremos devolvem 500.

## Decisão

1. `strict: true`, `noUncheckedIndexedAccess`, `noImplicitOverride`, `erasableSyntaxOnly`.
2. Formulário = `react-hook-form` + `zod` (`@hookform/resolvers`); o schema fica ao lado do formulário.
3. A validação do cliente **espelha** as regras do servidor (e-mail pelo mesmo regex; nome não vazio e
   sem NUL; horas semanais decimal > 0) e **acrescenta** tetos razoáveis que o servidor não tem
   (nome ≤ 120, horas ≤ 80).
4. **Política de senha no cliente**: mínimo de 12 caracteres, máximo de 128, sem regra de composição.
5. Erro de domínio do servidor (404/409/422 com `detail` em PT) é exibido como veio, no formulário.

```
[decision:E] form-validation — O cliente precisa validar, ou basta mostrar o erro do servidor?
Escolha: validar no cliente · Alternativas: confiar no 422 do servidor
Base: restaurant-hub `shared/infrastructure/http/error_handlers.py` — o handler de RequestValidationError devolve corpo constante, sem o campo (catálogo A.1)
Verificado: sustenta — `error_handlers.py` › `_VALIDATION_422_BODY = {"detail": "requisição inválida", "type": "validation_error"}`, devolvido pelo handler de `RequestValidationError` (lido em 2026-11-16)
Reversível: sim
```
```
[decision:E] password-policy — Qual política de senha a SPA impõe, se o backend não tem nenhuma?
Escolha: mínimo 12 caracteres, máximo 128, sem regra de composição · Alternativas: (a) 8 + letra e número (primeira versão desta Stage — descartada pela evidência); (b) sem política, como o backend
Base: OWASP ASVS 4.0.3, `4.0/en/0x11-V2-Authentication.md` — V2.1.1 "Verify that user set passwords are at least 12 characters in length (after multiple spaces are combined)"; V2.1.2 "passwords of at least 64 characters are permitted, and that passwords of more than 128 characters are denied"; V2.1.9 "no password composition rules limiting the type of characters permitted. There should be no requirement for upper or lower case or numbers or special characters" · o overview do produto já adota o ASVS 4.0.3 como referência de segurança (§10)
Verificado: sustenta — texto lido do raw do GitHub na tag v4.0.3 (linhas 43, 44 e 51 do arquivo). A alternativa (a) contrariava 2.1.1 e 2.1.9
Configuração candidata: mínimo por restaurante quando o backend ganhar política · Reversível: sim (constante `PASSWORD_MIN`)
```

## Consequências

- Erro de campo aparece antes da rede; o servidor continua sendo a autoridade.
- Limite do cliente que divergir do servidor é bug de UX, não de segurança: o servidor continua recusando.
- A política de senha vale só ao DEFINIR senha; o login aceita a senha que a conta já tem.
- Quando o backend ganhar política de senha ou tetos, alinhar as constantes (`features/auth/schemas.ts`,
  `entities/staff/model.ts`).

## Alternativas descartadas

- **Formulário controlado à mão**: 25 formulários × estado, erro e acessibilidade repetidos.
- **TanStack Form**: equivalente; `react-hook-form` tem o ecossistema shadcn e menos re-render.

> **Nota de 2026-12-29 (issue #438):** o backend ganhou a política de senha (ADR 0.0.0038 dele), com os
> mesmos números. As constantes de §Decisão 4 saíram de `features/auth` e `features/users` para
> `shared/lib/password.ts`, e o tamanho é contado em caracteres, como lá.
