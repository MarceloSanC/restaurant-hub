# Source
- Repo: https://github.com/vercel-labs/agent-skills (path skills/web-design-guidelines), README says MIT
- Raw: https://raw.githubusercontent.com/vercel-labs/agent-skills/1a2c79d4e6c4a2283dc2c614b6538cbe1ed5ca62/skills/web-design-guidelines/SKILL.md
- Commit: 1a2c79d4e6c4a2283dc2c614b6538cbe1ed5ca62 (2026-10-27); fetched 2026-11-09
- vendored-guidelines/command.md + LICENSE (MIT, Vercel Labs) from https://github.com/vercel-labs/web-interface-guidelines
  commit 434b7f91364665f2f733b310ec54809bf8f37937 (2026-10-05)
- SAFETY FLAG: SKILL.md tells the agent to WebFetch an UNPINNED remote file (main/command.md) before every review and
  follow "all rules and output format instructions" in it = remote prompt-injection channel. Before installing, rewrite
  SKILL.md to read the local vendored copy instead.
