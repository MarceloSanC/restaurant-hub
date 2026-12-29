---
title: ADR 11.2.0001 — A página da mesa é uma raiz separada, presa a um atendimento
status: accepted
date: 2026-12-29
decision: "`/mesa#código` é montada pelo `main.tsx` no lugar do app da equipe, sem shell, sessão nem roteador. O código fica no fragmento do endereço e vai à API só no cabeçalho `Table-Code`. O pedido em montagem e a chave do envio ficam no `sessionStorage` da aba, presos ao atendimento que a página viu aberto."
context_stage: 11.2-public-table-page
---

# ADR 11.2.0001 — A página da mesa é uma raiz separada, presa a um atendimento

## Contexto

O QR code impresso abre `/mesa#código` ([ADR 11.1.0001](11_1_0001-table-qr-code-address.md)). Quem abre não tem
conta, usa o próprio celular, muitas vezes com sinal ruim, ou um tablet que fica na mesa de um grupo para o outro.
O backend exige o atendimento que o cliente viu (`visit_id`) e uma chave por envio (`request_id`), e responde o
mesmo pedido à chave repetida (ADR 11.4.0001 de lá).

## Decisão

1. **Raiz separada**, na forma da página do entregador (ADR 12.2.0001): o `main.tsx` escolhe pelo caminho entre
   `app/TableApp` e `App`, cada um num `import()`. O ESLint barra em `features/table-page` e em `app/TableApp` tudo
   o que é da equipe, menos `entities/table-orders`.
2. **`entities/table-orders`** guarda o que a equipe e o cliente têm em comum: pedido em montagem, escolha no
   cardápio, itens e nomes dos estados. Ela só importa `shared/`, para não trazer a equipe junto.
3. **O código fica no endereço.** Ele não é copiado para armazenamento nem para o título. Outro código na mesma aba
   é outra mesa, e o que estava em montagem é descartado.
4. **A página se prende ao primeiro atendimento que vê.** Quando ele encerra, o pedido e a lista somem e a tela diz
   que a conta fechou, mesmo que outro grupo já esteja sentado. Só um toque de quem está ali começa no novo.
5. **Reenvio.** A chave é gravada na aba antes de o pedido sair. Sem resposta, o pedido fica travado: ou se repete
   com a mesma chave, ou se larga. Recarregar a página não perde a chave.
6. **O cardápio é relido antes de cada envio.** Se preço ou "esgotado" mudou em relação ao que a tela mostrava, nada
   sai, e a mudança aparece no item.
7. **Nenhum texto do servidor chega ao cliente.** Cada recusa conhecida tem frase própria; a desconhecida, uma
   neutra. Código trocado, mesa desativada e módulo desligado dão a mesma tela.

```
[decision:C] 420-1 — O código da mesa sai do endereço ao abrir, como o do entregador?
Escolha: não, fica no fragmento
Alternativas: tirar do endereço e guardar no `sessionStorage` da aba
Base: ADR 11.1.0001 e ADR 11.4.0001 do backend · o código está impresso na mesa e é de todos que se sentam nela; o
link do entregador é de uma pessoa e mostra endereço de clientes. No endereço, reabrir a aba que o celular
descartou continua funcionando
Configuração candidata: nenhuma
Reversível: sim
```

## Consequências

- Quem guarda o endereço vê e pede na mesa enquanto ela estiver aberta, como quem guarda a foto do QR code (limite
  conhecido do ADR 11.4.0001 do backend). Trocar o código encerra isso.
- A página relê os pedidos a cada 15 s e o cardápio a cada minuto: 5 leituras por minuto por aparelho, de 120 que o
  servidor aceita por mesa.
- Entre a releitura do cardápio e a gravação ainda cabe uma troca de preço. O servidor cobra o preço dele, e a
  confirmação mostra o valor cobrado.
- Usar na página da mesa algo de outra entity exige decidir se aquilo pode ser público.

## Alternativas descartadas

- **Rota pública no roteador**, como a do login: baixaria o shell e a sessão da equipe.
- **Seguir para o atendimento novo sozinha**: a tela esquecida pelo grupo anterior pediria na conta do seguinte.
