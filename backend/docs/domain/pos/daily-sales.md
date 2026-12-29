---
title: Domínio pos/daily-sales — a venda diária do PDV (teoria canônica)
description: Camada teórica do subdomínio daily-sales do BC pos — dia do caixa, código do PDV, substituição, arquivo no nosso modelo, ligação com o Eyemobile, acesso, o que os outros módulos leem e o pedido enviado ao PDV
when-use: Consultar antes de qualquer Stage que grave venda (10.2 a 10.4) ou que a leia (9.6 baixa de estoque, hub), antes de enviar pedido ao PDV e antes de mudar o modelo do arquivo
keywords: [domain, pos, daily-sales, venda, faturamento, pdv, codigo-pdv, csv, arquivo-modelo, importacao, eyemobile, sincronizacao, chave, loja, pedido, lingua-ubiqua]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-29
bounded_context: pos
subdomain: daily-sales
references:
  - ../../adr/10_1_0001-a-sales-day-is-replaced-whole-under-a-unit-lock.md
  - ../../adr/10_1_0002-the-sales-file-is-hostile-input.md
  - ../../adr/10_1_0003-manage-sales-for-owner-and-manager-per-unit.md
  - ../../adr/10_2_0001-eyemobile-sales-are-read-by-shift-day-with-the-guesses-in-one-module.md
  - ../../adr/10_3_0001-pdv-keys-are-stored-encrypted-with-a-named-server-key.md
  - ../../adr/10_3_0002-the-owner-connects-the-shop-and-the-manager-syncs.md
  - ../../adr/10_4_0001-scheduled-syncs-reread-the-last-closed-week-and-never-replace-a-file-day.md
  - ../../adr/10_5_0001-pdv-products-are-previewed-then-created-or-linked-never-overwritten.md
  - ../../adr/12_5_0001-pdv-delivery-orders-enter-once-and-never-overwrite-the-delivery.md
  - ../../adr/11_5_0001-table-orders-reach-the-pdv-through-a-stored-submission.md
  - ../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md
  - ../../adr/0_0_0039-an-account-has-an-optional-name-shown-to-whoever-reads-what-it-recorded.md
---

# Domínio pos/daily-sales — a venda diária

> **Camada teórica**: o *o quê* e o *porquê*. As decisões estão nos ADRs
> [10.1.0001](../../adr/10_1_0001-a-sales-day-is-replaced-whole-under-a-unit-lock.md) (dia e
> substituição), [10.1.0002](../../adr/10_1_0002-the-sales-file-is-hostile-input.md) (arquivo),
> [10.1.0003](../../adr/10_1_0003-manage-sales-for-owner-and-manager-per-unit.md) (acesso),
> [10.3.0001](../../adr/10_3_0001-pdv-keys-are-stored-encrypted-with-a-named-server-key.md) (guarda das
> chaves) e [10.3.0002](../../adr/10_3_0002-the-owner-connects-the-shop-and-the-manager-syncs.md) (ligação
> e sincronização).

## 1. Propósito e escopo

Saber o que cada unidade vendeu em cada dia, por produto, e quanto faturou. A venda acontece no PDV;
o Restaurant Hub guarda o resumo do dia, e não cada cupom.

Fica fora: pagamento, cupom fiscal, cancelamento e **qualquer dado do cliente final**. O produto é do
`catalog`, e a baixa do estoque, do `inventory`.

## 2. Língua ubíqua

| Termo | Definição |
|---|---|
| **Dia** | O dia do caixa: a venda de 1h da manhã pertence ao dia em que o turno abriu. |
| **Código no PDV** | O código com que o caixa identifica o produto. É por ele, e só por ele, que a venda nomeia o produto. |
| **Venda do dia** | Os produtos vendidos num dia numa unidade, um item por código, com a quantidade e o valor do dia inteiro. |
| **Valor total** | O que foi cobrado pela quantidade toda, já com desconto. Não é o preço unitário. |
| **Faturamento** | A soma dos valores totais, do dia ou do mês. |
| **Origem** | Arquivo enviado por uma pessoa, ou sincronização com o PDV. |
| **Chaves do PDV** | O par que o suporte do Eyemobile entrega ao restaurante. Lê todas as lojas da conta. |
| **Loja** | O ponto de venda na conta do Eyemobile. Cada unidade se liga a uma, e cada loja a uma unidade. |
| **Sincronizar** | Buscar no PDV a venda de uma unidade, num período de até 7 dias, e gravá-la. |

## 3. Regras da venda

1. **Importar o dia de novo substitui o dia inteiro.** O produto que saiu do arquivo corrigido deixa
   de estar vendido. Os outros dias não mudam.
2. **De dois envios ao mesmo tempo, vale inteiro o que entrou por último.** Nunca a soma, nunca metade
   de cada.
3. **Dia sem venda não é dia sem importação.** O primeiro é zero; o segundo não se sabe. O total do mês
   soma só os dias importados, e a lista mostra quais são.
4. Quantidade é maior que zero, com até três casas (venda por peso). Valor é zero ou mais, com duas
   casas; zero é a cortesia. Casa a mais é recusada, não arredondada.
5. O código é comparado exatamente: `001` e `1` são produtos diferentes, como no
   [`catalog`](../catalog/products.md) §3.
6. O nome é o que o PDV usou naquele dia. Mudar o nome no `catalog` não reescreve a venda.
7. Dia no futuro é recusado. "Futuro" é o dia que ainda não começou em lugar nenhum do mundo: a data
   de amanhã passa a partir das 7h de Brasília (ADR 10.1.0001).
8. Dia importado por engano se corrige com outro envio; não há como apagá-lo nem zerá-lo por arquivo.

## 4. O arquivo

O modelo é nosso: [`daily-sales-template.csv`](./daily-sales-template.csv), com dados fictícios.

| Coluna | O que é | Exemplo |
|---|---|---|
| `dia` | `dd/mm/aaaa` (ou `aaaa-mm-dd`) | `01/12/2026` |
| `codigo` | código no PDV, até 60 caracteres | `205` |
| `nome` | nome do produto, até 120 caracteres | `Filé à parmegiana` |
| `quantidade` | vírgula decimal, até três casas | `27,845` |
| `valor_total` | vírgula decimal, até duas casas, sem `R$` | `1078,20` |

1. Separador `;`, em UTF-8 ou Windows-1252: o que o Excel brasileiro grava. O arquivo que mistura as
   duas codificações é recusado; o CSV "Macintosh" não é suportado e pode trocar letras do nome. As colunas podem vir em
   outra ordem; coluna a mais ou a menos recusa o arquivo. O espaço em volta da célula é ignorado.
2. Um arquivo é de **uma unidade** e pode ter vários dias. Até 2 MB e 20 mil linhas de venda.
3. **Uma linha com defeito recusa o arquivo inteiro.** A resposta diz a linha, a coluna e o motivo de
   todos os defeitos (os 50 primeiros), sem repetir o conteúdo da célula. Aspas que não fecham e o
   limite de linhas encerram a leitura ali.
4. O mesmo código duas vezes no mesmo dia é defeito: a linha colada duas vezes dobraria a venda sem
   ninguém ver.
5. O Excel apaga o zero à esquerda (`007` vira `7`) e não há como perceber depois. A coluna `codigo`
   precisa estar formatada como **texto**. O código longo que ele troca por `7,89E+12` é recusado.
6. Nome que uma planilha leria como fórmula (`+ Bacon`) entra como veio. Quem um dia exportar planilha
   neutraliza (ADR 10.1.0002 §4).

## 5. Quem pode

| | Dono | Gerente, nas unidades dele | RH, funcionário, admin da plataforma |
|---|---|---|---|
| Ver o faturamento, importar e sincronizar a venda | sim | sim | não |
| Gravar e apagar as chaves do PDV, ver as lojas, ligar a unidade à loja | sim | não | não |

O admin da plataforma alcança as duas linhas quando entra no restaurante como dono. A ligação é só do
dono porque o gerente que ligasse a unidade dele à loja de outra veria o faturamento dela.

## 6. O que os outros módulos leem

Pela fachada de leitura (`application/facade.py`), que não autoriza (quem consome já autorizou):

- **a venda de um dia**, por código no PDV, com o instante da importação. A baixa de estoque
  compara o consumo do dia com o que já baixou, e não o instante: o reenvio pode trazer a mesma
  venda, e a ficha pode mudar sem reenvio ([`stock-ledger.md`](../inventory/stock-ledger.md) §9).
  Código sem produto no `catalog` é pendência, e não erro
  ([ADR 0.0.0034](../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md) §2);
- **o faturamento por dia** num intervalo, para o hub;
- **os produtos cadastrados no PDV** (código, nome e ativo), lidos na hora com as chaves do restaurante,
  para o `catalog` os importar
  ([ADR 10.5.0001](../../adr/10_5_0001-pdv-products-are-previewed-then-created-or-linked-never-overwritten.md)).
  As chaves não saem do `pos`;
- **os pedidos de entrega própria** de uma unidade num intervalo, lidos na hora, para o `delivery`
  ([ADR 12.5.0001](../../adr/12_5_0001-pdv-delivery-orders-enter-once-and-never-overwrite-the-delivery.md)).
  É a única leitura que devolve dado do cliente final, e só nome, telefone, endereço e observação de entrega. O `pos` não
  grava nada dela, e a venda diária continua sem nenhum.

Outra fachada, `PosOrderFacade`, **grava**: entrega ao PDV um pedido de mesa, para o `ordering`
([ADR 11.5.0001](../../adr/11_5_0001-table-orders-reach-the-pdv-through-a-stored-submission.md)).
Ela chama a rede, então não entra em transação, e responde o que se sabe do pedido: entrou, não entrou ou não se sabe.

## 7. A ligação com o Eyemobile

1. **As chaves são do restaurante, e não voltam.** Ficam cifradas no banco; a tela só sabe que existem e
   quando foram gravadas. Sem a chave de cifragem no servidor (`POS_CREDENTIAL_KEYS`), gravar é recusado.
   Gravar de novo substitui; apagar deixa a venda e as ligações.
2. **A sincronização pedida é de uma pessoa**, por unidade, de até 7 dias e até hoje no fuso da unidade. A
   venda gravada leva a conta de quem pediu. A agendada não tem autor. A venda do dia diz também o nome da
   conta, se ela tem um ([ADR 0.0.0039](../../adr/0_0_0039-an-account-has-an-optional-name-shown-to-whoever-reads-what-it-recorded.md)).
3. **Lê tudo antes de gravar.** Se o Eyemobile cai, demora ou responde torto no meio, nenhum dia muda, e a
   resposta diz se é caso de esperar ou de corrigir a ligação.
4. **O dia sincronizado substitui o que havia**, também o do arquivo. **Exceção:** o dia sem venda no PDV não
   apaga a venda enviada por arquivo. Ela fica, e a resposta lista o dia: pode ser um dia anterior ao PDV ou
   uma unidade ligada à loja errada.
5. **O dia de hoje fica pela metade** até ser sincronizado de novo depois do fechamento do caixa. Nada o marca.
6. **A sincronização agendada** (`python -m restaurant_hub.cli sync-sales`, uma vez por dia) relê, em cada
   unidade ligada, os sete dias até ontem: recupera os dias em que não rodou e corrige o que mudou depois. Ela
   **nunca troca a venda enviada por arquivo**, porque não há ninguém para confirmar. Parada por mais de sete
   dias, os mais antigos se buscam pela tela
   ([ADR 10.4.0001](../../adr/10_4_0001-scheduled-syncs-reread-the-last-closed-week-and-never-replace-a-file-day.md)).
7. A venda cancelada e os dados do cliente ficam de fora. A devolução é contada e não descontada (E2,
   abaixo); a venda em que os itens não somam o total também é contada.

## 8. O que só a chave real prova (lista da Stage 10.6)

O cliente do Eyemobile foi escrito pela especificação pública 1.10.0, sem chamar a API. Cada item é uma
suposição, com o lugar dela no código (`adapters/out/eyemobile/assumptions.py`, quando houver número E, e
`delivery_order_assumptions.py` ao lado, nos números P).

| # | O que se supôs | Como conferir com a chave |
|---|---|---|
| E1 | São venda os tipos 0 (crédito/ticket), 15 (pedido) e 18 (ecommerce); a baixa de produto (4) não é | Somar um dia por tipo e comparar com o relatório do caixa; ver se um pedido pago aparece duas vezes, como 15 e como 0 |
| E2 | A devolução (tipo 3) não é descontada, só contada | Fazer uma devolução e ver se o relatório do Eyemobile a desconta do dia |
| E3 | Loja que não é da conta responde 400 ou 404 | Pedir um identificador inventado |
| E4 | `start` e `end` filtram pela hora da venda e aceitam UTC; nenhum turno fica aberto por mais de um dia além do seu | Sincronizar um dia com venda depois da meia-noite; olhar `start` e `end` dos turnos de um mês |
| E5 | O código do produto é o `id` dele, igual em todas as lojas da conta | Comparar o `id` com o código do relatório que o restaurante usa no arquivo; vender o mesmo produto em duas lojas |
| E6 | O `total` do item já tem o desconto da venda e os complementos | O contador de vendas que não fecham, `unmatched_sale_count`, tem de dar zero num dia com desconto, com complemento e com taxa de serviço |
| E7 | `shift.date` à meia-noite é data; com hora, é um instante no fuso da unidade | Olhar o valor cru de um turno aberto às 22h |
| P1 | O pedido de outro aplicativo não vem com `provider` 0; a especificação só lista Eyemobile e iFood | Olhar o pedido de cada aplicativo que o restaurante usa, inclusive o redigitado no caixa |
| P2 | `GET /orders` vem do mais novo para o mais antigo. Sem indício disso, lê-se até 60 pedidos antigos e depois falha | Olhar a hora dos itens dos primeiros e dos últimos pedidos da lista |
| P3 | A hora do pedido é a do primeiro item, e a situação sai da dos itens: cancelado é o que tem todos cancelados ou rejeitados | Cancelar um pedido inteiro e um item só; cancelar a **venda** no caixa e ver se os itens mudam |
| P4 | A hora sem fuso é a do relógio da loja | Comparar `registered_time` com o relógio |
| P5 | A entrega registrada no caixa aparece em `/orders`, e não só como venda com endereço | Registrar uma no caixa e procurá-la |
| P6 | O valor é a soma dos itens não cancelados; não se sabe se foi pago nem onde fica a taxa de entrega. O que aguarda pagamento (4) fica de fora | Registrar uma entrega paga, uma a pagar na porta (ver se fica em 4) e uma com taxa |
| P7 | O item "entregue" (3) ou "coletado" (9) não diz que o cliente recebeu | Marcar como entregue na cozinha e ver o que muda |
| — | `quantity` pode vir como número ou texto; `data` das listas é uma lista, embora a especificação a declare objeto em lojas e produtos | A primeira leitura de cada rota |
| — | Não há limite de requisições documentado: um 429 é repetido, e respeita `Retry-After` até 10 s | Medir quantas páginas e quantos segundos leva sincronizar 7 dias; o prazo é de 50 s |
| — | O valor do dia bate com o relatório do Eyemobile | O aceite da 10.6 |

Ao olhar uma resposta crua, lembrar que ela traz nome, CPF e telefone do cliente: não a guarde em
arquivo do repositório, em issue nem em log.

## 9. O pedido enviado ao PDV: o que só a chave real prova

A especificação 1.10.0 tem `POST /orders`, e **não tem** rota para cancelar nem alterar o pedido. O que ela não diz
está em `adapters/out/eyemobile/order_assumptions.py`. Conferir na Stage 10.6, **antes** de ligar
`POS_ORDER_SENDING_ENABLED`, com um pedido de teste que alguém possa cancelar no caixa.

| # | O que se supôs | Como conferir com a chave |
|---|---|---|
| P1 | Pedido de mesa é `delivery_type` 0 (TAG); a documentação só lista mais dois, retirada (1) e entrega (2) | Enviar um e ver onde ele aparece no caixa e se imprime na cozinha |
| P2 | O evento do pedido é o único liberado (status 4) que tem a loja, no período de agora com um dia de folga (o fuso e a hora do fim não estão escritos); com nenhum ou com dois, não se envia | Listar os eventos da conta, o `start` e o `end` crus e as lojas de cada um |
| P3 | Loja que não é do evento responde 400 ou 404 | Pedir a loja de outro evento |
| P4 | 400, 404 e 422 são recusa; 401, 403 e 429 vêm antes de gravar; qualquer outro status não diz se entrou | Enviar com um produto inventado e com a chave errada, e olhar o caixa |
| P5 | O produto vai em `product_id`, com o mesmo código da venda (E5) | O item aparece no caixa com o nome certo |
| — | Dois pedidos com o mesmo `reference_key` são dois pedidos | Repetir o envio de teste; se o PDV recusar o segundo, a resposta perdida pode ser reenviada sozinha |
| — | O pedido enviado e depois pago não conta duas vezes na venda do dia (E1) | Sincronizar o dia do teste |
