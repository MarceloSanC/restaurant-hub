---
title: Domínio timeclock/attendance — marcações de ponto e previsto × realizado (teoria canônica)
description: Camada teórica do BC timeclock — marcação, fonte, identificação da pessoa, dia da jornada, pareamento sem direção, conciliação com a escala, tolerâncias, marcação ímpar, ajuste, retenção e LGPD; traz ainda o que confirmar no piloto e a divisão das Stages 7.2 a 7.5
when-use: Consultar antes de qualquer Stage do Step 7 e das leituras de ponto do hub (Step 8); é a base da 7.2, que começa daqui sem outra pesquisa
keywords: [domain, timeclock, attendance, ponto, marcacao, control-id, rhid, afd, nsr, pareamento, conciliacao, previsto-realizado, tolerancia, marcacao-impar, dia-operacional, corte, ajuste, retencao, lgpd, cpf]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
bounded_context: timeclock
subdomain: attendance
references:
  - ../scheduling/shift-scheduling.md
  - ../staff/workforce.md
  - ../../adr/0_0_0020-identity-use-cases-authorize-their-own-target.md
  - ../../adr/3_1_0002-minimal-employee-record-attributes.md
  - ../../adr/3_5_0001-cross-bc-facade-and-gateway-edge.md
  - ../../adr/4_1_0002-weekly-period-operational-day-and-allocation-hours.md
  - ../../adr/4_1_0005-unit-timezone-owned-by-identity.md
  - ../../adr/4_1_0006-termination-reconciled-on-read-and-guarded-delete-by-reverse-port.md
  - ../../adr/7_1_0001-time-records-come-from-the-afd-through-a-vendor-neutral-port.md
  - ../../adr/7_2_0001-attendance-is-computed-on-instants-from-effective-punches.md
  - ../../adr/0_0_0037-only-identity-issues-actors-and-commands-act-as-a-system-actor.md
  - ../../adr/7_4_0001-clock-sources-come-from-server-configuration-and-records-are-kept-with-their-cursor.md
  - ../../adr/10_4_0001-scheduled-syncs-reread-the-last-closed-week-and-never-replace-a-file-day.md
  - ../../adr/7_4_0002-attendance-permission-and-the-three-read-edges-of-timeclock.md
  - ../../adr/7_5_0001-timeclock-http-edge-says-unknown-and-names-the-clock-failures.md
  - ../../adr/7_5_0002-the-owner-links-clock-people-before-their-first-punch.md
---

# Domínio timeclock/attendance — marcações e previsto × realizado

> Escrito na Stage 7.1 (issue #327) só com documentação pública e legislação, sem acesso ao
> equipamento nem à conta do piloto. O que a documentação afirma está em §3 e no
> [ADR 7.1.0001](../../adr/7_1_0001-time-records-come-from-the-afd-through-a-vendor-neutral-port.md);
> o que só o piloto confirma está em §8. Regra marcada **(C)** é convenção nossa, reversível, sem
> fonte que a imponha.

## 1. Propósito e limites

O BC `timeclock` importa as marcações do relógio e as compara com a escala, por funcionário e por
dia (`overview.md` §3 › "importar marcações e exibir"). Na v1 é **só relatório**: sem alerta, sem
dinheiro, sem banco de horas.

**Não somos o sistema oficial de ponto.** A Portaria MTP 671/2021 chama de Programa de Tratamento de
Registro de Ponto o que gera o Espelho de Ponto e o Arquivo Eletrônico de Jornada (arts. 82 a 84).
Esse papel continua com o RHiD. O nosso relatório é cópia de trabalho, não gera AFD, AEJ nem espelho,
e a tela não deve dar a entender o contrário.

## 2. Língua ubíqua

| Termo | Significado |
|---|---|
| **Marcação** (`TimeRecord`) | Um registro de horário de uma pessoa num relógio. Imutável. **Não diz se é entrada ou saída.** |
| **Fonte** (`ClockSource`) | De onde vêm as marcações: um REP (equipamento, ou o REP-P da empresa no RHiD). Atende uma unidade na v1. |
| **NSR** (`sequence`) | Número sequencial que o REP dá a cada registro. É a identidade da marcação dentro da fonte e o cursor da leitura. |
| **Referência da pessoa** (`person_ref`) | Código opaco derivado do documento que vem no arquivo. Nunca o CPF em claro. |
| **Vínculo** (`ClockPersonLink`) | Liga uma referência a um registro de funcionário da unidade. |
| **Turno previsto** (`PlannedShift`) | Uma alocação da escala vigente, como o ponto a recebe. |
| **Bloco** | Turnos previstos da mesma pessoa encostados ou sobrepostos: entre eles não se espera marcação. |
| **Janela do dia** | Intervalo de tempo cujas marcações contam para um dia operacional (§4.1). |
| **Coberto até** (`covered_until`) | Instante até o qual se sabe que as marcações já chegaram. Só há falta antes dele. |

## 3. A marcação

### 3.1 O que o arquivo traz

O AFD (leiaute 004, de 31/07/2026) tem dois tipos de registro de marcação: o 3 (REP-C e REP-A) e o 7
(REP-P). Os dois trazem NSR (posições 1–9), data e hora com fuso, no formato
`AAAA-MM-ddThh:mm:00ZZZZZ` (11–34), e "CPF do empregado" (35–46). O tipo 7 traz ainda a data e hora
de gravação (47–70), o tipo de coletor (71–72) e se a marcação foi on-line ou off-line (73).

Consequências:

- **Precisão de minuto**: os segundos são "fixos com valor 00".
- **Sem direção.** Nenhum campo diz entrada ou saída. Quem decide é o pareamento (§4).
- **Marcação atrasada existe.** A off-line entra com NSR novo e horário velho. Por isso o cursor é o
  NSR, nunca a data, e nenhum dia fica "fechado": o relatório é calculado na leitura.
- Tipos 2, 4, 5, 6 e 9 não são marcação e são ignorados.

### 3.2 Invariantes

- Única por `(fonte, NSR)`; reimportar não muda nada. Conteúdo diferente com a mesma chave é
  anomalia: vale o primeiro, e registra-se no log sem dado pessoal.
- **Imutável**: nada no nosso sistema altera ou apaga uma marcação para corrigir jornada. É a mesma
  regra do ponto oficial, que veda "qualquer dispositivo que permita a alteração dos dados
  registrados pelo empregado" (Portaria 671, art. 74, IV).
- **Única exceção, técnica:** reler o arquivo do início e regravar os campos derivados (`person_ref`, e
  o instante quando o leiaute antigo não traz fuso). O NSR junta o valor velho ao novo e leva o vínculo
  junto. É o caminho para trocar a chave do código ou corrigir o fuso, e só funciona enquanto a fonte
  ainda tiver o arquivo.
- O horário é instante absoluto, de minuto inteiro. A escala vem no relógio da unidade, e é **ela** que
  se converte para instante, com o fuso da unidade
  ([ADR 4.1.0005](../../adr/4_1_0005-unit-timezone-owned-by-identity.md)). A conta inteira corre em
  instantes, e só o resultado volta para o relógio da unidade: na mudança de horário de verão o relógio
  repete ou pula uma hora, e nele as marcações sairiam de ordem
  ([ADR 7.2.0001](../../adr/7_2_0001-attendance-is-computed-on-instants-from-effective-punches.md)).
  Horário previsto que se repete vale na primeira passagem; o que foi pulado anda para a frente.

### 3.3 De quem é a marcação

O arquivo identifica pelo CPF. O cadastro de staff **não tem CPF** por decisão
([ADR 3.1.0002](../../adr/3_1_0002-minimal-employee-record-attributes.md)), e continua sem.

- O vínculo mora em `timeclock`: `(tenant, unidade, person_ref) → employee_id`. Uma referência aponta
  para no máximo um registro da unidade, e um registro tem no máximo uma referência.
- **Pessoa ≠ registro** (`workforce.md` §3.1): quem tem registro em duas unidades tem dois vínculos,
  um por unidade.
- **Vincular é ato humano.** O sistema lista as pessoas do relógio (nome e matrícula, lidos na hora e
  não gravados) e pode sugerir por nome igual, mas alguém confirma: o nome não é único no cadastro.
- **Só aparece para vincular quem já marcou o ponto na unidade**, ou já está vinculado a um registro
  dela: a lista do relógio é da empresa. Quem nunca marcou, só o dono vê e vincula, a pedido
  ([ADR 7.5.0002](../../adr/7_5_0002-the-owner-links-clock-people-before-their-first-punch.md)); para os
  outros, entra depois da primeira sincronização que trouxer uma marcação dela. Vincular antes é o que
  permite dizer que o recém-contratado faltou.
- **Escalado sem vínculo fica `pending`**, sinalizado como sem vínculo: as marcações dele podem estar
  guardadas sem identificação, então não se diz que faltou.
- **Marcação sem vínculo não some.** Fica guardada, fora das linhas do relatório, e a resposta diz
  quantas pessoas e marcações estão sem identificação no período. Ao vincular, as antigas passam a
  contar, porque o relatório é calculado na leitura.
- Registro desligado não aparece no relatório até a página de histórico
  ([ADR 4.1.0006](../../adr/4_1_0006-termination-reconciled-on-read-and-guarded-delete-by-reverse-port.md));
  vínculo e marcações permanecem. Registro com vínculo conta como "em uso" para a remoção definitiva; o
  port reverso que faria essa guarda ainda não existe no código (issue #194).
- **Limite declarado:** no REP-P o RHiD entrega o AFD **por empresa**. Com duas unidades no mesmo CNPJ,
  a marcação tipo 7 não diz em qual foi feita. O piloto tem uma unidade (`overview.md` §3 ›
  "ASSUM-4"); a rota por coletor pode resolver (§8, V3).
  A lista de pessoas do RHiD também é da empresa: enquanto uma fonte servir a mais de uma unidade, só o
  dono vincula por ela, para o gerente de uma unidade não ver a equipe da outra. Na v1, uma fonte atende
  uma unidade.

## 4. Pareamento

O pareamento é em sequência — "E1 – entrada 1 e S1 – saída 1; E2 – entrada 2 e S2 – saída 2" (MTE,
Perguntas e Respostas sobre a Portaria 671, nº 56) —, e a jornada que vira a noite é uma só, "não
importando se houve marcações em um dia depois do outro" (nº 58). O resto desta seção é **(C)**: o
que falta para aplicar isso a uma escala.

### 4.1 Janela do dia: a meia-noite e o corte

A meia-noite não separa nada. A fronteira entre o dia operacional D e o seguinte é o **horário de
corte** do restaurante ([ADR 4.1.0002](../../adr/4_1_0002-weekly-period-operational-day-and-allocation-hours.md),
default 05:00), afastado quando há turno perto dele. Com margem M = 3 h:

- `piso = fim do último turno de D + M` (sem turno em D: não há piso);
- `teto = início do primeiro turno de D+1 − M` (sem turno em D+1: não há teto);
- `piso ≤ teto`: a fronteira é o corte, trazido para dentro de `[piso, teto]`;
- `piso > teto`: a fronteira é o meio entre o fim de D e o início de D+1.

A marcação exatamente na fronteira é do dia seguinte. O corte é o do **dia seguinte** (é ele que
começa ali): o fotografado na escala que contém D+1 ou, sem escala, o da configuração atual. Por isso,
mudar o corte pode mover de dia marcações antigas de quem não tinha escala.

**Dias encostados.** Se o primeiro turno de D+1 começa quando o último de D acaba, ou antes (22:00–06:00
e 06:00–14:00), não há fronteira entre eles: os dois dias são lidos numa janela só, os turnos formam um
bloco, e cada linha mantém o seu dia operacional.

| Último turno de D acaba | Primeiro de D+1 começa | Fronteira (corte 05:00) |
|---|---|---|
| — | — | 05:00 |
| 02:00 | 16:00 | 05:00 |
| 04:00 | 16:00 | 07:00 |
| 23:00 | 06:00 | 03:00 |
| 02:00 | 06:00 | 04:00 |
| 06:00 | — | 09:00 |

Para saber a janela de um período é preciso ler a escala com **um dia a mais de cada lado**, e as
marcações com dois.

### 4.2 Passos

Para cada pessoa vinculada e cada dia operacional:

1. **Formar blocos** com os turnos previstos do dia (§2).
2. **Tirar repetidas.** Em ordem, descarta-se a marcação feita a menos de 5 minutos da última mantida:
   uma repetida inverte o resto do dia. A descartada continua gravada. Exceção: na troca entre turnos
   encostados, duas marcações em minutos diferentes, ambas a menos de 5 minutos da troca, são saída e
   entrada, e ficam; uma terceira ali é repetida. A comparação atravessa a fronteira do dia: a repetição
   de uma saída não abre o dia seguinte.
3. **Repartir as marcações entre os blocos** pelo meio do vão entre dois blocos seguidos. Com um bloco
   só, todas são dele. Assim, a batida esquecida no almoço não estraga o jantar.
4. **Parear dentro do bloco**, em sequência. Número par: cada par é um período trabalhado.
5. **Número ímpar.** Exceção primeiro: dois blocos seguidos com **uma** marcação cada, a primeira mais
   perto do início do seu bloco e a segunda mais perto do fim do seu, são quem trabalhou direto pelo
   vão: um período só, dividido no meio dele. Fora isso, o bloco fica **incompleto** (§4.3).
6. **Descartar o que não encosta no bloco.** Período sem nenhum minuto em comum com o bloco vira
   trabalho fora de escala (§5.2), não cumprimento atrasado.
7. **Dividir entre os turnos do bloco** no início de cada turno seguinte. Horário de borda que não veio
   de marcação sai sinalizado como inferido. Passar da troca por **menos de 5 minutos** não é ter
   trabalhado no turno vizinho: o período fica inteiro do lado em que está quase todo. Sem isso, quem
   saiu às 15:03 e faltou ao turno das 15:00 apareceria como presente que saiu cedo.

### 4.3 Marcação ímpar

O sistema **não adivinha** a batida que falta. O turno fica `incomplete`: as horas realizadas são
**desconhecidas** (nulo, nunca zero) e ficam fora das somas. Com uma marcação só, ela aparece como
entrada ou saída conforme o limite do bloco de que está mais perto (empate: entrada); com três ou
mais, aparecem a primeira e a última. O MTE também trata a jornada ímpar como erro a tratar, "para
toda entrada […] deve necessariamente corresponder uma saída" (nº 56).

### 4.4 Horas realizadas e intervalo

- Soma dos períodos do turno, em minutos inteiros de tempo decorrido: a noite em que o relógio volta uma
  hora tem uma hora a mais de trabalho, embora o previsto não mude.
- Se há pausa entre os períodos, o intervalo é o **batido** e nada mais se desconta.
- Se há um período só, desconta-se o intervalo **declarado** na escala, sem passar de zero. A CLT
  permite "a pré-assinalação do período de repouso" (art. 74, § 2º), então não bater o intervalo é
  prática legal, não erro.
- O previsto em minutos vem pronto da escala (`shift-scheduling.md` §3.6.10); `timeclock` não recalcula.

## 5. Conciliação

### 5.1 Situação do turno previsto

Uma linha por alocação. Avaliam-se nesta ordem:

| Situação | Quando |
|---|---|
| `pending` | Ainda não dá para dizer: `covered_until` antes do fim do turno; ou marcação ímpar com `covered_until` antes do fim da janela do dia. |
| `absent` | Nenhum período no turno, e `covered_until` já passou do fim dele. |
| `incomplete` | Marcação ímpar no bloco, e a janela do dia já terminou. |
| `late` | Entrada depois do início, além da tolerância. |
| `early_leave` | Saída antes do fim, além da tolerância. |
| `on_time` | O resto, inclusive quem ficou além do fim. |

- Atraso e saída antecipada podem acontecer juntos. A linha de quem trabalhou traz sempre os dois números
  (`late_minutes`, `early_leave_minutes`), contados desde o primeiro minuto; a situação mostra o
  primeiro da ordem. Em `pending`, `absent` e `incomplete` os dois são nulos: não foram medidos.
- Horas realizadas: zero em `absent`, nulas em `pending` e `incomplete`. O `pending` mostra a entrada, se
  já houver, e nunca a saída: a última marcação pode ser o começo do intervalo.
- Num bloco `incomplete` de vários turnos, todos ficam `incomplete`; a entrada aparece no primeiro e a
  saída, no último.
- Num bloco de vários turnos, atraso só existe no primeiro com presença, e saída antecipada, no
  último. Pausa na troca de turno não é uma coisa nem outra.
- **Falta exige cobertura.** `covered_until` não é a hora do nosso botão "sincronizar": o relógio pode
  estar sem rede. Quando a fonte informa a última comunicação do equipamento, vale a mais antiga das
  duas. Unidade nunca sincronizada não tem falta, só `pending`. Com mais de um relógio na unidade, vale
  a cobertura do mais atrasado; faltando a de um deles, não se sabe.

### 5.2 Trabalho fora de escala

`unscheduled`: **uma linha por pessoa e dia**, com a primeira entrada, a última saída e a soma. Uma
linha por período contaria como dois extras quem bateu o intervalo. Com número ímpar, as horas ficam
nulas. Trocar duas pessoas de turno sem mexer na escala aparece como uma falta e um fora de escala;
corrigir a escala corrige o relatório.

### 5.3 Tolerâncias

- Duas, por restaurante, em minutos inteiros de 0 a 120: atraso e saída antecipada. "Além" é
  estritamente maior.
- **Default 5 e 5.** A base é a CLT, art. 58, § 1º: "Não serão descontadas nem computadas como jornada
  extraordinária as variações de horário no registro de ponto não excedentes de cinco minutos,
  observado o limite máximo de dez minutos diários." A regra é de pagamento; aqui serve só de default.
  O limite diário de dez minutos não entra na v1, que não calcula pagamento.
- Mudar a tolerância muda a leitura do passado também: nada é gravado como resultado.

### 5.4 Qual escala vale

A **escala vigente** no momento da leitura, como em toda leitura de scheduling. Saber "o que valia
naquele dia" é evolução, com a trilha de auditoria da escala como fonte (`shift-scheduling.md`
§3.10.3).

### 5.5 Exemplos que a 7.2 transforma em teste

Turno 16:00–00:00 com 60 min de intervalo, tolerâncias 5/5, dia já coberto. São teste desde a 7.2, com a
mesma numeração (`tests/unit/features/timeclock/domain/services/test_domain_doc_examples.py`); 22 e 23
entraram com ela.

| # | Marcações | Resultado |
|---|---|---|
| 1 | 15:56 · 20:00 · 21:00 · 00:03 | `on_time`, 427 min |
| 2 | 16:04 · 00:00 | `on_time`, 416 min (desconta os 60 declarados) |
| 3 | 16:20 · 23:30 | `late`, atraso 20, saída antecipada 30, 370 min |
| 4 | 15:58 | `incomplete`, entrada 15:58, horas nulas |
| 5 | 00:02 | `incomplete`, saída 00:02, horas nulas |
| 6 | 15:58 · 20:00 · 00:02 | `incomplete`, 15:58 e 00:02, horas nulas |
| 7 | 15:58 · 16:00 · 00:02 | `on_time`, 424 min (16:00 é repetida) |
| 8 | nenhuma | `absent` |
| 9 | 15:58, coberto até 22:00 | `pending` |
| 10 | 10:00 · 14:00 | `absent` + `unscheduled` de 240 min |

Turno partido 11:00–15:00 e 18:00–23:00, sem intervalo declarado:

| # | Marcações | Resultado |
|---|---|---|
| 11 | 11:00 · 15:02 · 17:58 · 23:00 | dois `on_time`, 242 e 302 min |
| 12 | 11:00 · 17:58 · 23:00 | `incomplete` e `on_time` de 302 min |
| 13 | 11:00 · 23:00 | dois `on_time`, 330 e 390 min, borda 16:30 inferida |
| 14 | 11:00 · 15:00 | `on_time` e `absent` |
| 15 | 11:00 · 18:00 | dois `incomplete` |

Turnos encostados 11:00–15:00 e 15:00–19:00:

| # | Marcações | Resultado |
|---|---|---|
| 16 | 11:03 · 19:00 | dois `on_time`, 237 e 240 min, borda 15:00 inferida |
| 17 | 11:00 · 14:00 | `early_leave` de 60 min e `absent` |
| 18 | 11:00 · 14:50 · 15:20 · 19:00 | dois `on_time`, 230 e 220 min |
| 19 | 11:00 · 14:58 · 15:01 · 19:00 | dois `on_time`, 238 e 239 min |
| 22 | 11:00 · 15:03 | `on_time` de 243 min e `absent` |
| 23 | 14:57 · 19:00 | `absent` e `on_time` de 243 min |

Dias encostados, 22:00–06:00 em D e 06:00–14:00 em D+1:

| # | Marcações | Resultado |
|---|---|---|
| 20 | 22:00 · 14:00 | dois `on_time`, 480 e 480 min, borda 06:00 inferida |
| 21 | 22:00 · 06:00 | `on_time` em D e `absent` em D+1 |

Sem turno: 18:00 · 20:00 · 20:30 · 23:00 → um `unscheduled`, 18:00–23:00, 270 min.

**Limites declarados.** Duas omissões num bloco dão número par e o par errado. Quem está fora de escala
e atravessa o corte fica com dois dias ímpares. Quem trabalha direto pelo vão entre dois dias não
encostados fica com dois `incomplete`. Quando a escala foi salva com turnos **sobrepostos** (a política
pode ser só aviso), o total do bloco é certo e cada minuto conta uma vez, mas a divisão entre as linhas é
aproximada, e o realizado fica menor que a soma dos previstos; com dois turnos começando na mesma hora, um
deles sai como `absent`. Quem trabalha direto por **três** blocos, batendo só na primeira entrada e na
última saída, fica com `incomplete`, `absent` e `incomplete`: a exceção do passo 5 vale para dois.

## 6. Ajuste manual

- Regra de domínio: **ajuste nunca toca a marcação.** Se existir, é um registro à parte (incluir um
  horário, ou desconsiderar uma marcação), com autor, motivo e instante, e a linha sai marcada como
  ajustada. É o limite que a Portaria dá ao tratamento: "acrescentar informações para complementar
  eventuais omissões no registro de ponto […] ou indicar marcações indevidas" (art. 82, parágrafo único).
- **Na v1 não há ajuste no nosso sistema** (recomendação, pergunta P1 em §10): a correção oficial é no
  RHiD. O manual descreve a inclusão de ponto na tela de apuração, e o AFD guarda só o que foi batido;
  logo, a correção feita lá **não chega** pelo AFD, e o turno continua `incomplete` aqui.
- A conciliação recebe uma lista de marcações efetivas. Um ajuste futuro só muda quem monta a lista.

## 7. Dados pessoais, acesso e retenção

- **Categorias.** Jornada é dado pessoal. Biometria é dado sensível (Lei 13.709/2018, art. 5º, II) e
  **nunca entra**: nem face, nem foto, nem template. Também não entram senha, cartão e CPF em claro.
- **Papéis.** O restaurante é o controlador; nós e a Control iD, operadores. Os termos do fabricante
  dizem o mesmo dele: "O Cliente figura como Controlador de Dados".
- **Base legal.** O registro em si apoia-se em obrigação legal do empregador (CLT, art. 74, § 2º, para
  mais de 20 trabalhadores; LGPD, art. 7º, II). A nossa comparação com a escala é gestão da jornada; o
  restaurante informa os funcionários dela (art. 6º, I e VI). A escolha da base é do controlador, com
  o jurídico dele.
- **Retenção.** Nenhum artigo lido da Portaria 671 (72 a 101) fixa prazo de guarda das marcações.
  A referência é a prescrição trabalhista: cinco anos, até dois após o fim do contrato (Constituição,
  art. 7º, XXIX; CLT, art. 11). Recomendação (P2 em §10): guardar **5 anos** contados da marcação e
  depois apagar. Efeito: a primeira remoção só vence cinco anos após a primeira importação, então a
  rotina de limpeza não bloqueia a v1. O fim do contrato do restaurante apaga tudo do restaurante.
- **Quem vê e quem faz** ([ADR 7.4.0002](../../adr/7_4_0002-attendance-permission-and-the-three-read-edges-of-timeclock.md)):

| Capacidade | Quem | Escopo | Permissão |
|---|---|---|---|
| Ver o relatório | dono, gerente, RH | unidade | `manage_attendance` |
| Sincronizar | dono, gerente, RH | unidade | `manage_attendance` |
| Vincular pessoa a funcionário | quem gerencia o cadastro (dono, gerente, RH) | unidade | `manage_staff` |
| Ver e vincular quem nunca marcou na unidade | dono | restaurante | `manage_staff` e `manage_tenant` |
| Ler e mudar tolerâncias | dono | restaurante | `manage_tenant` |

  O funcionário consulta o próprio ponto no RHiD. A credencial do RHiD é segredo do servidor, de um
  operador criado só para isso, com o mínimo de acesso. Ela vem da configuração do servidor; o
  [ADR 7.4.0001](../../adr/7_4_0001-clock-sources-come-from-server-configuration-and-records-are-kept-with-their-cursor.md) diz como passa a ser por restaurante.

## 8. O que só o piloto confirma

Lista fechada. Tudo é leitura, com o dono presente e sem levar dado real para o repositório: os
exemplos de teste são anonimizados.

| # | Confirmar | Por que muda algo |
|---|---|---|
| V1 | Há assinatura ativa do RHiD, e dá para criar um operador para integração. A API pública está liberada no plano? | Sem isso, o canal passa a ser rede local ou arquivo. **É a parte aberta do ASSUM-1.** |
| V2 | Modelo e número de série do relógio (iDFace ou iDClass Facial) e o `model` dele em `GET /device`. | Define se é REP-C ou coletor de REP-P. |
| V3 | Qual rota devolve as marcações: AFD por equipamento, AFD com `idCompany + 99000000`, ou AFD por coletor. O NSR é contínuo em cada uma? | Define a fonte e a unidade da marcação. |
| V4 | Forma da resposta: texto puro ou texto dentro de JSON; codificação; resposta de período vazio. | A documentação declara `application/json` e mostra exemplo `text/plain`. |
| V5 | Todas as pessoas têm CPF em `GET /person`? É o mesmo número do AFD? Como vêm os demitidos? | Sem CPF, a pessoa aparece como não identificada. |
| V6 | `nsrInicial` inclui o próprio número? Funciona sem datas no leiaute 671? | Afeta só o adapter: relê-se um registro, sem duplicar. |
| V7 | Duração do token, código devolvido quando expira e limite de chamadas. | Não documentados. |
| V8 | Significado e fuso de `lastSyncDate`; quanto a marcação demora a chegar ao RHiD. | É o que sustenta `covered_until` e, com ele, a falta. |
| V9 | Hora e fuso do relógio estão certos? | Relógio errado vira atraso de todos. |
| V10 | A equipe bate o intervalo ou só entrada e saída? | O domínio trata os dois casos; muda o que explicar ao dono. |
| V11 | Ponto incluído ou excluído no RHiD aparece em `GET /apuracao_ponto`? Com que campos? | Só importa se a resposta de P1 for trazer as correções do RHiD. |
| V12 | Quantos CNPJs e unidades usam o mesmo RHiD. | Limite de §3.3. |

## 9. Divisão das Stages

| Stage | Entrega | Depende de | Paralelo |
|---|---|---|---|
| **7.2** domínio | `TimeRecord`, `ClockPersonLink`, `PlannedShift`, `ToleranceConfig`, `AttendanceStatus`; janela, pareamento e conciliação puros; os exemplos de §4.1 e §5.5 como teste — *fechada pela Stage 7.2 (ADR 7.2.0001)* | 7.1 | com 7.3 |
| **7.3** adapter Control iD | leitor de AFD (leiautes 003 e 004) e cliente do RHiD atrás do port `TimeRecordSource`, com o fake e o teste de contrato; sem banco e sem rota — *fechada pela Stage 7.3 (nota no ADR 7.1.0001)* | 7.1 | com 7.2 e 7.4 |
| **7.4** aplicação e persistência | **fechada pela Stage 7.4** (ADRs 7.4.0001 e 7.4.0002): ports, use cases de sincronizar, vincular e consultar; tabelas de fonte, vínculo, marcação e configuração; fachada de leitura em scheduling | 7.2 | com 7.3, sobre o fake |
| **7.5** HTTP (nova) | **fechada pela Stage 7.5** (ADRs 7.5.0001 e 7.5.0002): rotas, permissões, `covered_until`, pessoas sem vínculo; o que muda no contrato do frontend está em `frontend/docs/backend-requests.md`. A sincronização automática ficou fora (issue #75) | 7.4 | com 7.3, sobre o fake |
| Ativação no piloto (issue) | rodar V1–V12, configurar a credencial, vincular a equipe | 7.3, 7.5, deploy | — |

O bloco antigo punha a persistência na 7.3, o que a fazia esperar o domínio e travava a 7.4. Com a
persistência na 7.4, **só a ativação depende do piloto**. O port do ADR 7.1.0001 é o que permite a
paralelização: quem começar primeiro entre 7.3 e 7.4 o cria.

Insumos que já existem: `ScheduleRepository.list_in_range`, o fuso pela fachada de identity, os
registros pela fachada de staff e, desde a 7.4, a `ScheduleReadFacade` de scheduling. Não existem:

- a rotina que apaga o que passou dos 5 anos (§7): a importação já não traz o que passou do prazo;
- a guarda de remoção de staff por port reverso (issue #194): o vínculo entra nela quando ela existir, e
  a 7.4 não a espera;
- agendador: a sincronização automática é um comando chamado de fora (abaixo), e o meio sai da Stage 6.2.

O comando é `python -m restaurant_hub.cli sync-timeclock` (issue #400,
[ADR 10.4.0001](../../adr/10_4_0001-scheduled-syncs-reread-the-last-closed-week-and-never-replace-a-file-day.md)).
Lê cada relógio configurado, página por página, até o fim, com o ator de sistema `timeclock_sync`
([ADR 0.0.0037](../../adr/0_0_0037-only-identity-issues-actors-and-commands-act-as-a-system-actor.md)). O
cursor recupera o tempo parado, até o prazo de guarda; o relógio que falha não impede os outros.

**Turno previsto que scheduling expõe:** id da alocação, id do funcionário, id da função, dia
operacional, início e fim (relógio da unidade), intervalo efetivo e minutos previstos. O corte fotografado
vem **por dia**, e não no turno: a janela precisa dele também no dia em que a pessoa não trabalha.

### 9.1 Onde o contrato previsto do frontend não se sustenta

`frontend/src/shared/api/planned.ts` e o mock de ponto. A API da Stage 7.5 já sai como na coluna "Fica";
a SPA ainda usa o contrato previsto (`frontend/docs/backend-requests.md` › "Ponto"):

| Previsto hoje | Problema | Fica |
|---|---|---|
| Mock gera marcação com `kind: in/out` | O arquivo não tem direção | Direção é resultado do pareamento |
| Seis situações, sem `incomplete`; turno encerrado sem saída sai `on_time` | Esconde a batida esquecida | Sétima situação, `incomplete` |
| `worked_minutes: number` | Zero parece "não trabalhou" | `number \| null` |
| Uma situação por linha | Perde atraso com saída antecipada | `late_minutes` e `early_leave_minutes` |
| `last_sync_at` decide a falta | O relógio pode estar atrasado em relação à nuvem | Acrescenta `covered_until` |
| `connected` e `device_label` do restaurante | A fonte é da unidade, e pode haver mais de uma | Lista de fontes com unidade, nome e última leitura |
| Nada sobre pessoa sem vínculo | Sem vínculo não há relatório | Contagem no relatório e tela de vínculo |
| `unscheduled` por par de marcações | Intervalo batido conta como dois extras | Uma linha por pessoa e dia |
| Tolerância default 10 | Sem base | 5 (§5.3) |
| Janela fixa de 3 h antes e 6 h depois do turno | Ignora o turno vizinho e o corte | Janela do dia (§4.1) |
| Configuração marcada como Stage 7.2 | A 7.2 é só domínio | Stage 7.5 |

No hub (Step 8), `incomplete` precisa de lugar próprio: fica fora da pontualidade e das horas cumpridas
**e** o previsto dele sai da base da comparação, com a contagem de incompletos sempre ao lado. Sem isso,
esquecer a batida melhora a pontualidade em silêncio e piora as horas cumpridas.

`actual_in` e `actual_out` como relógio da unidade, sem fuso, e a faixa 0–120 da tolerância se mantêm.

## 10. Perguntas ao dono

Até a resposta vale a recomendada; nenhuma bloqueia a 7.2.

- **P1 — Quando alguém esquece de bater o ponto, onde se corrige?** (a) Só no RHiD; aqui o turno
  aparece como "incompleto" e o relatório não muda (**recomendada**: um lugar só para corrigir, o
  oficial). (b) Também aqui, com autor e motivo: acrescenta tela, permissão e tabela, e o número pode
  divergir do espelho oficial. (c) Trazer as correções do RHiD: depende de V11.
- **P2 — Por quanto tempo guardar as marcações?** (a) 5 anos (**recomendada**: acompanha o prazo para
  ações trabalhistas). (b) 2 anos: menos dado guardado, menos histórico no hub; exige já a rotina de
  limpeza. (c) Enquanto o restaurante for cliente: mais simples, difícil de justificar na LGPD.

## 11. Registro das decisões

```
[decision:C] D-WINDOW — onde separar as marcações de dois dias
Escolha: corte do restaurante, afastado por turno a menos de 3 h · Alternativas: meia-noite; corte puro; janela fixa por turno · Degrau (C): 1
Base: ADR 4.1.0002 (dia operacional pelo corte); MTE, Perguntas e Respostas nº 58 "não importando se houve marcações em um dia depois do outro"
Verificado: sustenta (2026-12-28); a regra dos dias encostados entrou depois da revisão de completude
Configuração candidata: margem por restaurante · Reversível: sim (nada é gravado como resultado)

[decision:C] D-ODD — o que fazer com marcação ímpar
Escolha: situação própria, horas nulas, sem adivinhar · Alternativas: usar o horário previsto; descartar a última; contar como cumprido · Degrau (C): 4
Base: MTE, Perguntas e Respostas nº 56 "jornadas com número de marcações únicas ou ímpares no AEJ estarão automaticamente erradas"
Verificado: sustenta (2026-12-28); a resposta trata do AEJ, aqui vale por analogia
Configuração candidata: nenhuma · Reversível: sim

[decision:C] D-TOLERANCE — default das tolerâncias
Escolha: 5 e 5 minutos · Alternativas: 10 e 10 (mock); 0 · Degrau (C): 3
Base: CLT art. 58, § 1º "não excedentes de cinco minutos"
Verificado: sustenta (2026-12-28); a regra é de pagamento, aqui só dá o default
Configuração candidata: já é configuração · Reversível: sim

[decision:C] D-DUPLICATE — repetição da mesma batida
Escolha: menos de 5 minutos da última mantida · Alternativas: só o mesmo minuto; não tratar · Degrau (C): 5
Base: [SEM-FONTE-PRIMÁRIA]
Verificado: não verificado (§4.2) — convenção sem port, schema, contrato nem segurança
Configuração candidata: valor por restaurante · Reversível: sim
```

## 12. Referências

Acesso em 28 dez. 2026.

- BRASIL. **Portaria MTP nº 671, de 8 de novembro de 2021**, arts. 72 a 101, texto compilado
  (arquivo de 08/12/2026 no portal).
  https://www.gov.br/trabalho-e-emprego/pt-br/assuntos/legislacao/portarias-1/portarias-vigentes-3/WORDPortarian671de8denovembrode2021compilada08.12.20261.pdf
  (Os Anexos V e VI foram revogados pela Portaria MTP nº 1.486/2022; o leiaute vigente é o do portal.)
- BRASIL. Ministério do Trabalho e Emprego. **Leiaute do Arquivo Fonte de Dados — AFD**, versão 004,
  31/07/2026.
  https://www.gov.br/trabalho-e-emprego/pt-br/assuntos/inspecao-do-trabalho/fiscalizacao-do-trabalho/leiaute-do-arquivo-fonte-de-dados-afd.pdf
- BRASIL. Ministério do Trabalho e Emprego. **Perguntas e Respostas sobre a Portaria nº 671/2021**,
  nº 53, 54, 56 e 58.
  https://www.gov.br/trabalho-e-emprego/pt-br/assuntos/inspecao-do-trabalho/fiscalizacao-do-trabalho/Perguntas%20e%20Respostas%20REP
- BRASIL. **Decreto-Lei nº 5.452/1943** (CLT), arts. 11 (Lei nº 13.467/2017), 58, § 1º (Lei nº
  10.243/2001) e 74, § 2º (Lei nº 13.874/2019).
  https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm
- BRASIL. **Constituição Federal**, art. 7º, XXIX (EC nº 28/2000).
  https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm
- BRASIL. **Lei nº 13.709/2018** (LGPD), arts. 5º, II; 6º, I, III e VI; 7º, II; 16.
  https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm
- CONTROL iD. RHiD API, API iDClass, API Linha de Acesso, datasheet do iDFace e Manual do RHiD
  (Tela de Apuração): endereços no ADR 7.1.0001. **Termos de uso — Controladores de Acesso e Relógios
  de Ponto**. https://www.controlid.com.br/legal/acessoeponto.pdf
