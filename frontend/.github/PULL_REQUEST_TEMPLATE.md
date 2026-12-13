Closes #<num-issue>

## O que muda
<resumo em 2–4 frases>

## Como testar
1. <passo 1>
2. <passo 2>
3. <resultado esperado>

## Checklist
- [ ] `npm run check` verde (typecheck, lint com fronteiras, testes com cobertura, build)
- [ ] Tela nova tem os quatro estados (carregando, erro, vazio, dado) e teste contra o mock real
- [ ] Testado no navegador nos dois modos (`VITE_USE_MOCK=true` e `false`), tema claro **e** escuro, e em largura de celular
- [ ] Sem cor crua nem `dark:` (só tokens); texto de interface em PT-BR, sentence case
- [ ] Rota nova do backend: `gen:api` rodado e alias em `schema.ts` · rota prevista: tipo em `planned.ts` + `PLANNED` + handler no mock
- [ ] `docs/roadmap.md` e `docs/backend-requests.md` sincronizados (se a mudança promove uma rota ou fecha uma lacuna)

## Notas para o revisor
<pontos de atenção, decisões `[decision]` tomadas>
