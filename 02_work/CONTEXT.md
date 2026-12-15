# Work on Windows

Read the request and the current chat packet. Identify the target machine, project, inputs and evidence of success. Use the actual entry point the user relies on. For a defect reproduce it, preserve a minimal failing check, repair the source and run a fresh comparison. A regression on Windows belongs to this repository independently of the Omarchy edition.

1. Run `.\Richy.cmd checkpoint --task TASK --goal "..." --done "..." --next "..." --evidence "..."`. Save corrections with [state](../memory/CONTEXT.md).
2. Choose a path below. Use a private personal origin for shared work. Check intended recipients and permissions before publishing results, messages or issue comments.
3. Exercise visible behavior in the signed-in session. Verify target, observations and fresh evidence. Record a blocker if a dependency is missing. Run [regressions](../tests/CONTEXT.md) with matching coverage.
4. Finish with a [handoff](../03_handoff/CONTEXT.md) and confirm the packet with resume. Use `.\Richy.cmd attention question` or `.\Richy.cmd attention done` for a native sound when requested.

| Need | Route |
| --- | --- |
| Files or API data | Use MCPFS tools relative to the configured root and GitHub issue reads for the requested repository |
| See an app or automate it | [Navigation](../.agents/skills/richy-navigation/SKILL.md) and [Computer Use](../.agents/skills/computer-use/SKILL.md) |
| Show a result | [Show Me](../.agents/skills/show-me/SKILL.md) |
| Decide impact or diagnose failure | [Blast radius](../.agents/skills/blast-radius/SKILL.md) or [Diagnosing bugs](../.agents/skills/diagnosing-bugs/SKILL.md) |
| Independent changes | [Worker coordination](workers/CONTEXT.md) |
| Windows test lab | [VM setup, lifecycle and handoff](../.agents/skills/windows-vm/SKILL.md) |
| Design, simplify or review a website or product interface | [UI & Web Designer](../.agents/skills/web-designer/SKILL.md) |
| Design a workspace | [ICM Architect](../.agents/skills/icm-architect/SKILL.md) |
