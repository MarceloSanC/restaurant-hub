---
title: ADR 12.2.0001 — A página do entregador é uma raiz separada, e o link fica só na aba
status: accepted
date: 2026-12-29
decision: "`/entrega#código` é montada pelo `main.tsx` no lugar do app da equipe, sem shell, sessão nem roteador. O código sai do endereço ao abrir, fica no `sessionStorage` da aba e vai à API só no cabeçalho `Courier-Token`. O que foi marcado sem sinal fica na mesma chave até o servidor responder."
context_stage: 12.2-courier-page
---

# ADR 12.2.0001 — A página do entregador é uma raiz separada, e o link fica só na aba

## Contexto

O entregador não tem conta: o link é a credencial e mostra nome, endereço e telefone de clientes (ADR
12.4.0001 do backend). Ele abre a página na rua, com sinal ruim, e sai dela a toda hora para o mapa e o
telefone, o que faz o navegador descartar e recarregar a aba.

## Decisão

1. **Raiz separada.** O `main.tsx` escolhe pelo caminho entre `app/CourierApp` e `App`, cada um num `import()`.
   Uma rota do roteador traria o shell e a sessão junto, porque o roteador os importa. O ESLint barra
   `entities/`, `app/` e outra feature nos arquivos da página.
2. **O código** é lido do fragmento e tirado do endereço na mesma hora. Fica no `sessionStorage`: recarregar
   funciona, e fechar a aba o esquece. Quando o link deixa de valer, a chave é apagada, a não ser que falte
   enviar algo.
3. **O que foi marcado** entra numa fila guardada na mesma chave (id da entrega e desfecho, sem dado do
   cliente) e só sai dela com a resposta do servidor. A fila é reenviada quando uma leitura responde, quando a
   rede volta e pelo botão. Reenviar é seguro porque o backend responde o mesmo ao desfecho repetido.
4. **As paradas não são guardadas.** Sem sinal para recarregar, a página não abre.

```
[decision:C] 422-1 — Onde o link fica enquanto a aba está aberta?
Escolha: `sessionStorage`
Alternativas: (a) só em memória: recarregar perde o link; (b) `localStorage`: sobra no celular depois da
entrega e vale para outras abas; (c) manter no endereço: fica visível, e vai junto se o entregador compartilhar a página
Base: issue #422; ADR 12.4.0001 do backend
Configuração candidata: nenhuma
Reversível: sim
```

## Consequências

- Abrir a página pelo histórico, depois de fechada, pede o link de novo.
- O histórico do navegador pode guardar o endereço como foi aberto. Encerrar a saída ou trocar o link resolve.
- O app da equipe passou a ser um `import()` a mais no início.
- Página pública nova (a da mesa) pode usar a mesma forma.

## Alternativas descartadas

- **Rota pública no roteador**, como a do login: baixaria o shell e a sessão da equipe.
- **Service worker para abrir sem sinal**: guardaria dado de cliente no aparelho.
