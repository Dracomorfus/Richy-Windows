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

When asked to show the result, open the actual page immediately after creating or finding it. Pass its URL or path directly to show_me without a kind, or use the CLI. Do the same for a login page. Leave sign-in to the user. Avoid extra launch prompts, screenshots of pages, and duplicate windows. Respect a request for background work or a preview. Only use the most recent page fallback if it is the intended one.

    .\Richy.cmd show https://example.org/
    .\Richy.cmd show .\index.html
    .\Richy.cmd show .\notes.md
    .\Richy.cmd show find brief.pdf
    .\Richy.cmd show timeline --steps "Mon · build" "Wed · review" "Fri · release"
    .\Richy.cmd show chart traffic.csv --style line --note "Weekly visits"
    .\Richy.cmd show frame clip.mp4 --at 00:00:15

With no target, show opens the latest HTML under MCPFS or generated views. Find searches MCPFS for an unambiguous filename. Frame needs FFmpeg. Markdown disables raw HTML.
