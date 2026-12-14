---
name: show-me
description: Reveal a file in Explorer, display an image, open a web page, or render charts, process diagrams and regression reports.
---

# Show Me

Use the desktop-enabled MCP tool `show_me` for files relative to MCPFS. Use the CLI for an explicit user-supplied absolute path. Select one surface and verify it with the user or the observed desktop.

```powershell
.\Richy.cmd show reveal "C:\Work\brief.pdf"
.\Richy.cmd show image "C:\Work\diagram.png"
.\Richy.cmd show url https://github.com/
.\Richy.cmd show flow --title "Development" --steps Claim Implement Review Test
.\Richy.cmd show chart results.csv --label Test --value Time --interactive
.\Richy.cmd show report
```

Use `--preview` to save a view or resolve a path without opening it. For a generated picture, first save the requested image via the user's connected image tool, then open the verified image. Charts and diagrams are generated offline. Avoid opening untrusted active documents. A launch request alone does not establish what is visible.
