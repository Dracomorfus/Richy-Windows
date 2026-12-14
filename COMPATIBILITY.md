# Windows compatibility

| Workflow | Windows implementation | Verification boundary |
| --- | --- | --- |
| Resume, compact, hand off | SessionStart hook, task pointers, sourced corrections, atomic writes, Windows file locks | Hook JSON replay, including isolation and withdrawn fields. Enable project hooks in your client. |
| Plan and develop | Same numbered work stages and worker claim states, Windows-safe Git plumbing, local worktrees | Disposable bare origin and scope checks. Remote account changes stay opt-in. |
| Show Me | Explorer selection, associated viewer, browser, SVG, HTML, Markdown, timelines, charts, frames and reports | Explorer and generated output checked. Image synthesis needs a connected provider. |
| Computer Use | UI Automation, native process and window handles, foreground checks, keyboard navigation and visible-window capture | Tested on a disposable WPF app. Custom-drawn and elevated apps can require human interaction. |
| Local data | Encrypted manual GitHub or managed Drive snapshots, restore to a fresh folder, optional Workspace session sync | Windows DPAPI tested. Remote account and transport cases use fixtures. |
| Track improvement | GitHub CLI account, optional GitHub Issues and Projects, Linear through Codex, Langfuse exporter with readback | Simulated service responses do not establish remote connectivity. |
| Emulation | Windows-only lab using Docker Desktop, persistent disk, local RDP and explicit case exchange | Guest detection exercised. No nested install, boot or lifecycle tests. |
| Richy Manager | Native WPF first-run form, settings, CLI and tray controls | Needs Windows PowerShell and an interactive session. ZIP setup downloads a fresh Git checkout. Use the CLI for scripted installs. |
| Platform integration | Richy.cmd, Setup.cmd and PowerShell for Windows | No Linux compositor, phone emulator, voice stack or upstream mirroring. Guided WinGet setup and optional tested updates from the trusted origin. Sign-in stays in each client. |
| Background browser | Isolated Edge or Chrome, public GET learning and replay, visible login handoff | Local HTTP fixtures. No reuse of personal sessions or replay of writes. |
| Quick menu and tray | Optional Windows Terminal, WPF, WinForms and RegisterHotKey | Use an unlocked Windows desktop. A local policy restricting Add-Type can prevent tray startup. The CLI is independent. |
| Chat | Native model CLI via Richy.cmd start or local MCP in a compatible app | Live Codex reply tested. Claude, OpenCode and Grok still require live client verification. |

## Keeping this repository independent

Updates come from the Windows project's own origin. Review incoming changes and run regression comparisons before adopting them. There is no updater tied to a personal checkout. Do not copy active session folders, private Git settings, VM disks or account data into source.
