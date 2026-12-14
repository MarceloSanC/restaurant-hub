---
name: shadcn
description: Regras de composição, estilo, formulário e ícones no padrão shadcn/ui (Radix + CVA + Tailwind v4) aplicadas às primitivas de src/shared/ui. Use ao criar ou alterar componente, formulário, diálogo, menu, tabela, badge ou estado vazio/carregando — e ao revisar UI.
user-invocable: false
---

# shadcn/ui — regras (adaptado ao restaurant-hub-frontend)

> **Adaptação local** da skill oficial `shadcn-ui/ui@8ab2771` (MIT — ver `SOURCE.md`, `LICENSE.md`).
> Removidos por segurança e por não se aplicarem: a injeção `!npx shadcn@latest info`, o
> `allowed-tools` que pré-aprovava a CLI, os fluxos de CLI/registry/preset/MCP e as regras de chat.
> **Este projeto NÃO usa a CLI do shadcn**: as primitivas foram escritas à mão em `src/shared/ui/`
> (Radix — `base: radix`) e os nomes locais estão em `docs/DESIGN.md` §3. Onde as regras abaixo
> citam um componente que não existe aqui (`InputGroup`, `ToggleGroup`, `Empty`, `Spinner`), use o
> equivalente local da tabela ou crie a primitiva em `shared/ui` seguindo o mesmo molde.

## Princípios

1. **Use a primitiva existente antes de markup próprio** (`src/shared/ui`).
2. **Componha, não reinvente.** Configuração = Tabs + Card + controles. Painel = Card + gráfico + tabela.
3. **Variantes antes de estilo próprio.** `variant="outline"`, `size="sm"`.
4. **Cores semânticas.** `bg-accent`, `text-muted-foreground` — nunca `bg-blue-500`.

## Regras críticas

### Estilo e Tailwind → [rules/styling.md](./rules/styling.md)
- `className` para **layout**, não para recolorir/retipografar a primitiva.
- Sem `space-x-*`/`space-y-*`: `flex` + `gap-*` (`flex flex-col gap-*` para pilhas).
- `size-*` quando largura = altura; `truncate` em vez de `overflow-hidden text-ellipsis whitespace-nowrap`.
- **Sem `dark:` manual** — tokens já mudam com o tema. `cn()` para classes condicionais.
- Sem `z-index` manual em overlays (Dialog, Popover, Menu cuidam do empilhamento).

### Formulários → [rules/forms.md](./rules/forms.md)
- Layout de formulário com `FieldGroup` + `Field` (local: `src/shared/ui/field.tsx`), nunca `div` com `space-y`.
- Grupo de checkboxes/radios com `FieldSet` + legenda.
- Validação: `data-invalid` no `Field`, `aria-invalid` no controle (o `Field` local já faz).
- Erro de servidor fora de campo: `FormError`.

### Estrutura de componentes → [rules/composition.md](./rules/composition.md)
- Itens sempre dentro do grupo (`MenuItem` dentro de `MenuContent`/`MenuGroup`).
- `asChild` (Radix) para trigger customizado (ex.: `Button asChild` + `Link`).
- **Dialog/Sheet sempre com título** (`DialogHeader title=…`; `sr-only` se precisar esconder).
- Card completo: `CardHeader`/`CardTitle`/`CardDescription`/`CardContent`/`CardFooter`.
- Botão em andamento: `pending` (spinner + disabled), não um `isLoading` ad hoc.
- `TabsTrigger` dentro de `TabsList`. `Avatar` sempre com fallback (o local usa iniciais).

### Use componentes, não markup → [rules/composition.md](./rules/composition.md)
- Aviso em linha: `Callout`. Estado vazio: `EmptyState`. Toast: `toast()` do `sonner` (projeto Radix).
- `Separator` em vez de `<hr>`/`border-t` solto. `Skeleton` para carregamento. `Badge` para status.

### Ícones → [rules/icons.md](./rules/icons.md)
- Ícone dentro de `Button`/`MenuItem`/`Badge` herda o tamanho do componente — **não** ponha `size-4` nele.
- Passe o ícone como componente (`icon={CheckIcon}`), não como string.
- Decorativo: `aria-hidden`. Botão só-ícone: `aria-label`.

## Customização de tema → [customization.md](./customization.md)
Tokens em `src/index.css` (`:root`, `.dark`, `@theme inline`). Novo token = variável nos dois temas + linha
no `@theme inline`. O acento é trocado em runtime pela preferência do usuário (`shared/theme/appearance.tsx`).
