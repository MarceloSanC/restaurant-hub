---
name: web-design-guidelines
description: Revisa código de UI contra as Web Interface Guidelines (acessibilidade, foco, formulários, animação, tipografia, URL como estado, ações destrutivas). Use quando pedirem "revise minha UI", "checar acessibilidade", "auditar design", "revisar UX" — e antes de fechar qualquer tela nova.
metadata:
  author: vercel (adaptado)
  version: "1.0.0-local"
  argument-hint: <arquivo-ou-padrão>
---

# Web Interface Guidelines (cópia fixada)

> **Adaptação local** de `vercel-labs/agent-skills@1a2c79d` (MIT — ver `SOURCE.md`). A skill original
> mandava baixar, a cada revisão, um `command.md` **não fixado** do GitHub e obedecer às instruções
> dele — um canal de injeção remota. Aqui as regras vêm da cópia vendorizada e fixada em
> `vendored-guidelines/command.md` (`vercel-labs/web-interface-guidelines@434b7f9`, MIT).
> **Não busque a versão remota.**

## Como funciona

1. Leia `vendored-guidelines/command.md` (regras + formato de saída).
2. Leia os arquivos pedidos (ou pergunte quais).
3. Aplique as regras e reporte no formato `arquivo:linha` da cópia.

## Ajustes deste projeto (prevalecem sobre a cópia)

- **Sentence case** em títulos e botões (PT-BR), não Title Case.
- Regras de hidratação/`priority`/`next/*` não se aplicam (SPA Vite, sem SSR).
- "Use nuqs" → estado na URL com `useSearchParams` do React Router.
- Teclado em elementos interativos: Radix e `<button>` nativo já cobrem; verifique só markup próprio.
- Tokens, componentes e texto de interface: `docs/DESIGN.md` é a fonte do projeto.
