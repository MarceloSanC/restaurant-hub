---
title: ADR 11.1.0001 — O QR code da mesa abre `/mesa#código`, gerado no navegador
status: accepted
date: 2026-12-28
decision: O QR code impresso leva `{origem da SPA}/mesa#{código da mesa}`. O código vai no fragmento e a página do cliente o manda à API no cabeçalho `Table-Code`. A imagem é desenhada no navegador com `qrcode.react`, em SVG.
context_stage: 11.1-tables-and-kitchen-screens
---

# ADR 11.1.0001 — O QR code da mesa abre `/mesa#código`, gerado no navegador

## Contexto

Cada mesa tem um código que, no backend, é o que autoriza o cliente a pedir sem login (Stage 11.4 dele). O
endereço vai para o papel antes de a página do cliente existir (Stage 11.2 do frontend): depois de impresso,
mudar custa reimprimir todas as mesas. O ADR 11.4.0001 do backend pede que o código vá no fragmento.

## Decisão

1. **Endereço**: `{origem}/mesa#{código}`, montado só em `features/table-orders/lib/table-link.ts`. O fragmento
   não é enviado ao servidor, então o código não entra em log de acesso nem em `Referer`.
2. **Origem**: a de onde a folha foi aberta. Aberta em `localhost`, a tela avisa que o celular não chega lá.
3. **Desenho**: `qrcode.react` (licença ISC, sem dependências), em SVG: não perde nitidez no papel, e o código não
   sai do navegador. Correção de erro Q e margem de 4 módulos, preto no branco também no tema escuro.
4. O endereço sai escrito por extenso embaixo da imagem, e a folha avisa que a página do cliente ainda não existe.

```
[decision:P] 391-1 — Que endereço vai impresso no QR code da mesa?
Escolha: `{origem}/mesa#{código}` (P delegado — opção recomendada)
Alternativas: (a) `/mesa/{código}` no caminho; (b) `/mesa?codigo=…`; (c) domínio curto próprio
Base: ADR 11.4.0001 do backend · (a) e (b) gravam a credencial em log de acesso; (c) exige domínio que não existe
Configuração candidata: nenhuma
Reversível: até a primeira impressão; depois, só com redirecionamento do endereço antigo ou reimpressão
```

## Consequências

- A Stage 11.2 do frontend tem de servir a rota pública `/mesa` e ler o código do fragmento.
- Trocar o domínio da SPA invalida as folhas impressas, a menos que o antigo redirecione (o fragmento sobrevive).
- Uma dependência nova no pedaço das telas de mesas e cozinha, que o navegador só baixa ao abrir uma delas.

## Alternativas descartadas

- **Imagem gerada no backend**: rota e dependência lá para o que o navegador desenha com o que já tem.
- **Serviço externo de QR code**: mandaria a credencial da mesa a um terceiro.

## Nota — a página existe

**2026-12-29 — Stage 11.2, issue #420 ([ADR 11.2.0001](11_2_0001-table-page-is-a-separate-root.md)).** O aviso do
item 4 de §Decisão saiu da folha. No lugar, ela lembra que o cliente só pede com a mesa aberta.
