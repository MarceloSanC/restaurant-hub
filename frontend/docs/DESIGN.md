---
title: Design — regras de interface do restaurant-hub-frontend
description: Princípios visuais, tokens, padrões de tela, texto de interface e acessibilidade
when-use: Antes de criar ou alterar qualquer componente ou tela
status: done
created_at: 2026-11-09
updated_at: 2026-11-09
---

# Design — restaurant-hub-frontend

Ferramenta de trabalho B2B para dono, gerente, RH e funcionário de restaurante — usada no
computador do escritório **e** no celular entre um serviço e outro. Prioridades, nesta ordem:
**clareza → velocidade de uso → consistência → personalidade**. Destilado das skills
`web-design-guidelines`, `shadcn`, `frontend-design` e `tailwind-v4` (ver `.claude/skills/`).

## 1. Princípios

1. **Uma ação principal por tela**, visualmente dominante (botão `default`). As demais são `outline`/`ghost`.
2. **O dado é o herói.** Números em `tabular`, rótulos discretos, nada de decoração que compete com a informação.
3. **Mostrar o estado real do sistema**: prévia (`PreviewNotice`), em desenvolvimento (`NotAvailableState`),
   modo demonstração (selo no topo). Nunca fingir que algo gravou.
4. **Mobile first de verdade**: funcionário consulta a escala no celular. Toda tela funciona a partir de 360 px;
   tabelas rolam dentro do card; ações viram coluna.
5. **Customizável pelo usuário**: tema (claro/escuro/sistema), acento e densidade em Configurações → Aparência.

## 2. Tokens (Tailwind v4, `src/index.css`)

- Cores só por token semântico: `bg-background`, `bg-card`, `text-muted-foreground`, `bg-accent`,
  `text-positive|negative|warning-text|info`, `bg-chart-1..6`. **Proibido** `bg-orange-500`, hex, e `dark:`.
- Raio: `rounded-md` (controles), `rounded-lg` (cards), `rounded-xl` (cartão de auth).
- Espaço: pilhas com `flex flex-col gap-*` (nunca `space-y-*`); `size-*` quando largura = altura.
- Sombras v4: `shadow-xs` (controles/cards), `shadow-md` (popovers), `shadow-lg` (diálogos).
- Foco: `focus-visible:ring-2 ring-ring` em tudo que é interativo; `outline-hidden` (não `outline-none`).

## 3. Componentes (`src/shared/ui`)

| Precisa de… | Use |
|---|---|
| Ação | `Button` (`default`, `outline`, `ghost`, `subtle`, `destructive`, `link`; `pending` para mutação) |
| Agrupar conteúdo | `Card` + `CardHeader/CardTitle/CardDescription/CardContent/CardFooter` |
| Formulário | `FieldGroup` + `Field` (label, descrição, erro com `aria-*`) + `Input`/`Textarea`/`Select`/`Checkbox`/`Switch`/`RadioGroup` |
| Opções relacionadas | `FieldSet` com legenda |
| Erro de servidor no form | `FormError` |
| Confirmação destrutiva | `ConfirmDialog` (verbo específico; o erro aparece dentro do diálogo) |
| Diálogo / painel lateral | `Dialog` + `DialogContent` + `DialogHeader` (título obrigatório) / `SheetContent` |
| Menu de ações | `Menu` + `MenuItem` (`tone="destructive"` para destrutivas) |
| Abas | `Tabs` + `TabsList` + `TabsTrigger` + `TabsContent` |
| Lista tabular | `Table` + … (rolagem horizontal embutida) |
| Status | `Badge` (`positive`, `negative`, `warning`, `info`, `neutral`, `accent`, `outline`) |
| Aviso em linha | `Callout` |
| Carregando / vazio / erro | `Skeleton`/`PageSkeleton`, `EmptyState`, `ErrorState` |
| Recurso previsto | `PreviewNotice` (topo da tela) + `PreviewBadge` (título) |
| KPI | `Stat` dentro de `Grid` |
| Cabeçalho de página | `PageHeader` (um único `h1`; define o `<title>`) dentro de `Page` |
| Feedback de mutação | `toast.success(...)` / `toast.error(...)` |
| Configuração liga/desliga | `SettingRow` + `Switch` |

Gráficos (Recharts): cores de `var(--chart-N)` em **ordem fixa** (paleta validada pelo `validate_palette.js`
da skill `dataviz` nos dois temas — o resultado medido está no comentário dos tokens em `src/index.css`;
trocar um tom exige rodar o validador de novo); cor de status (`positive`/`negative`/`warning`) nunca vira série; eixo e grade com `var(--border)`/`var(--muted-foreground)`;
legenda sempre presente com mais de uma série; tooltip com valor formatado por `shared/lib/format`;
**todo gráfico tem resumo textual** (tabela ou frase) para leitor de tela.

## 4. Padrões de tela

- **Lista**: `PageHeader` com a ação "Novo X" → filtros (busca + selects; estado na URL quando faz sentido) →
  `Card` com `Table` (desktop) ou lista de cartões (mobile) → `EmptyState` com a mesma ação.
- **Detalhe**: cabeçalho com nome + status + menu de ações → `Tabs` por assunto → cada aba salva sozinha.
- **Formulário**: uma coluna, campos na ordem em que a pessoa pensa; botão principal no fim; "Cancelar" volta.
- **Configuração**: seções em `Card` com `SettingRow`; salvar explícito quando há validação cruzada,
  imediato (toggle) quando a mudança é isolada e reversível.

## 5. Texto de interface (PT-BR)

- **Sentence case** em títulos e botões ("Novo funcionário", não "Novo Funcionário").
- Botão diz o que acontece: "Desligar Ana", "Publicar escala", "Enviar convite" — nunca "OK"/"Confirmar".
  O mesmo verbo do início ao fim do fluxo (botão "Publicar" → toast "Escala publicada").
- Erro diz **o que houve e como resolver**: "Este e-mail já tem login. Use outro ou vincule a conta existente."
- Vazio é convite à ação: "Nenhum funcionário ainda. Cadastre o primeiro para montar a escala."
- Termos do domínio (overview §9): escala, turno, função, demanda, jornada fixa / sob demanda, extra,
  publicar, previsto × realizado, Unidade Geral. "Funcionário" é o registro; "usuário"/"login" é a conta.
- Datas `dd/MM/yyyy`, horas `HH:mm`, durações `7h30` — sempre por `shared/lib/format`.

## 6. Acessibilidade (WCAG 2.1 AA)

- Todo controle com rótulo (label visível ou `aria-label` em botão de ícone). Ícone decorativo: `aria-hidden`.
- Contraste ≥ 4.5:1 para texto (o `--warning-text` existe para isso).
- Erros anunciados (`role="alert"`), carregamento com `aria-busy`, "Pular para o conteúdo" no shell.
- Navegável só por teclado; diálogos prendem o foco (Radix) e têm título.
- Alvos de toque ≥ 36 px no mobile; nada depende só de cor (status com texto/ícone).
- Respeitar `prefers-reduced-motion` (global no CSS).
