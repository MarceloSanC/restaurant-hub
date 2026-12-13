---
name: data-shape-evidence
description: Invocar antes de decidir qualquer coisa que dependa da FORMA do dado no Postgres — ordenação e colação de nomes, paginação ou limite, índice, "esse campo nunca é nulo?", "quantos por tenant?" — e sempre que uma decisão citar número vindo de doc, ADR ou roadmap em vez de medição da sessão. É o par da evidence-resolution para perguntas que se respondem medindo, não lendo uma fonte.
---

# Evidência da forma do dado antes de decidir

Decisão que depende do dado se toma **olhando linhas reais no Postgres**, não o nome da coluna,
não o número que um doc registrou e não o que o código "deveria" produzir. Recomendação certa
apoiada em premissa rasa é o pior caso: parece sólida e leva para o lugar errado.

Pergunta que se responde lendo uma fonte (lei, RFC, doc da biblioteca, ADR) é da
[`evidence-resolution`](../evidence-resolution/SKILL.md). Esta é para a que se responde **medindo**.

## Quando usar

- Ordenação e colação: como os nomes aparecem numa listagem (acento, maiúscula, homônimos).
- Paginação, limite ou teto: quantas linhas por tenant e por unidade existem de fato.
- Índice: `EXPLAIN (ANALYZE, BUFFERS)` e cardinalidade antes de criar ou dispensar um.
- "Coluna sempre preenchida", "valor nunca repete": antes de virar regra ou constraint.
- Antes de citar, num ADR ou issue, qualquer número sobre volume ou distribuição.

## Onde medir

No **Postgres da sua worktree** (`docker compose up -d --wait postgres`, porta do `.env` dela),
nunca no de outra frente. O piloto ainda não roda em produção: medição de engine (colação,
plano, constraint) vale com linhas sintéticas **declaradas como tal**; medição de volume e
distribuição só vale sobre dado real e, sem ele, vira **limitação nomeada** (§Como registrar).

## Os cinco testes

### 1. Puxe linhas, não só agregados

Um `COUNT(*)` agrupado esconde a estrutura. Traga as linhas com as colunas que importam e **leia**.
Padrões distintos dentro do mesmo agregado só aparecem aí.

> **Caso medido aqui (2026-12-13, issue #169).** O ADR 3.3.0003 fixou as listagens de staff em
> `ORDER BY name COLLATE "C"`, para o fake e o Postgres concordarem byte a byte. Ordenando dez nomes
> típicos de equipe no Postgres 16.14 da worktree (consulta abaixo):
>
> | `COLLATE "C"` | `COLLATE "pt-BR-x-icu"` |
> |---|---|
> | Ana Souza, Bruno Lima, Elaine Costa, Otávio Freitas, **Zé Carlos**, ana paula, Ângela Prado, Érica Nunes, Íris Rocha, Óscar Mendes | ana paula, Ana Souza, Ângela Prado, Bruno Lima, Elaine Costa, Érica Nunes, Íris Rocha, Óscar Mendes, Otávio Freitas, Zé Carlos |
>
> Cinco dos dez nomes vão parar **depois de "Zé"**: inicial acentuada ou minúscula. A decisão do
> ADR acerta o que prometeu (ordem total e determinística), mas a listagem que o gerente vê não é
> alfabética. Ninguém tinha olhado linha com acento. A colação ICU `pt-BR` existe no banco
> (`pg_collation`), então ordenar para exibição em `pt-BR` e manter `id` como desempate é uma
> alternativa medível — decidir isso é outra issue; aqui ficou o fato.
>
> ```sql
> WITH names(name) AS (VALUES ('Ana Souza'), ('Ângela Prado'), ('Bruno Lima'), ('Érica Nunes'),
>   ('Elaine Costa'), ('Zé Carlos'), ('ana paula'), ('Óscar Mendes'), ('Otávio Freitas'), ('Íris Rocha'))
> SELECT row_number() OVER (ORDER BY name COLLATE "C") AS pos_c, name,
>        row_number() OVER (ORDER BY name COLLATE "pt-BR-x-icu") AS pos_pt_br
> FROM names ORDER BY name COLLATE "C";
> ```
> Ambiente: `PostgreSQL 16.14 on x86_64-pc-linux-musl`; banco com `datcollate = en_US.utf8`,
> provedor `c`. Linhas sintéticas (o piloto ainda não tem dado real); o que se mede é o engine.

### 2. Teste contra o que o campo **reconcilia**, nunca contra o nome

O nome da coluna é rótulo. O significado é o valor com que ela fecha. Some ou cruze o candidato com
cada coluna plausível antes de traduzi-lo numa regra.

> No food-intel (Stage 16.1), o movimento `AD` foi lido como "adiantamento" pelo nome; a soma fechava
> com a coluna de **desconto** em 51.817 de 51.817 linhas.

### 3. Prove que a guarda morde antes de confiar no "100%"

Afirmação de cobertura total é suspeita até você ver o denominador e o sentinela. Coluna que nunca é
nula torna "100% preenchidos" verdadeiro e vazio ao mesmo tempo. Conte o **valor real**, não a
ausência de nulo (aqui: `user_id` vazio × `NULL`, `weekly_hours` zero × ausente, id em branco).

### 4. Simule cada opção sobre uma linha real e diga o que ela faz

Não compare abordagens em abstrato. Pegue **uma** linha concreta e escreva o que cada opção produz.
A que erra aparece sozinha — como no caso do §1, onde a mesma lista em duas colações mostra o que
o usuário veria.

### 5. Remeça o número do doc e confira se a medição delegada aconteceu

Número em doc envelhece, e medição que um ADR delega "para a Stage seguinte" muitas vezes não é feita.
Antes de apoiar uma decisão num número registrado, meça de novo.

## Como registrar

O número medido entra no registro da decisão (ADR, corpo da issue, `[decision]` da
`evidence-resolution`) **com a data, a consulta e o ambiente** (versão do Postgres, real × sintético).
Número datado que já existe no doc **não se reescreve**: some a medição nova ao lado — reescrever
registro datado é falsificar histórico.

Quando a medição que decidiria não é possível (sem dado real, sem histórico), **nomeie a limitação**
em vez de preencher com suposição.

## Gotchas

- **Git Bash reescreve caminho de container.** `psql -o /tmp/x` vira `C:/…/Temp/x` e falha;
  exporte `MSYS_NO_PATHCONV=1` antes do `docker compose exec`.
- **Heredoc do Bash come barra invertida e aspas.** Grave a consulta com Write, copie para o
  container (`docker cp`) e rode com `psql -f`.
- **O pipe do `psql` pelo terminal do Windows pode quebrar UTF-8** — acento vira `?`. Grave a saída
  dentro do container (`-o`) e traga com `docker cp`.
- **Um consumidor por vez no Postgres da worktree**: medição junto com `make check` ou com teste de
  integração dá erro de setup e deadlock falsos.
- **DDL para testar (índice, constraint) só no Postgres da sua worktree**, e desfaça; nunca no de
  outra frente.
