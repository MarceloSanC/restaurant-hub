# Source
- Repo: https://github.com/shadcn-ui/ui (path skills/shadcn) — official; docs https://ui.shadcn.com/docs/skills
- Raw base: https://raw.githubusercontent.com/shadcn-ui/ui/8ab27715521cbd4f87ae6886cd989cbb678f6de7/skills/shadcn/
- Commit: 8ab27715521cbd4f87ae6886cd989cbb678f6de7 (2026-11-08); fetched 2026-11-09
- License: MIT (repo LICENSE.md copied)
- Downloaded: SKILL.md, cli.md, customization.md, mcp.md, registry.md, rules/{base-vs-radix,composition,forms,icons,styling}.md
- NOT downloaded: rules/chat.md, design-system.md, design-system-page.md, evals/, agents/openai.yml, assets/, scripts/showcase-coverage.mjs
- SAFETY FLAGS:
  1. SKILL.md body contains !`npx shadcn@latest info --json` = dynamic context injection: Claude Code EXECUTES it
     (unpinned npm package, network) every time the skill loads.
  2. Frontmatter `allowed-tools: Bash(npx shadcn@latest *)` pre-approves arbitrary shadcn CLI subcommands (add/apply/init --force)
     without a prompt, @latest unpinned.
  3. Workflow tells agent to run `npx shadcn@latest docs` and fetch returned URLs; community registries pull third-party code.
