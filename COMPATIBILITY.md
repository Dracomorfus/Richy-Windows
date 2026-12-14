# Windows compatibility

| Workflow | Windows implementation | Verification boundary |
| --- | --- | --- |
| Resume, compact, hand off | SessionStart hook, task pointers, sourced corrections, atomic writes, Windows file locks | Hook JSON replay, including isolation and withdrawn fields. Enable project hooks in your client. |
| Plan and develop | Same numbered work stages and worker claim states, Windows-safe Git plumbing, local worktrees | Disposable bare origin and scope checks. Remote account changes stay opt-in. |
| Show Me | Explorer selection, associated viewer, browser, SVG, HTML, charts and reports | Explorer and generated output checked. Image synthesis needs a connected provider. |
| Computer Use | UI Automation, native process and window handles, foreground checks, keyboard navigation and visible-window capture | Tested on a disposable WPF app. Custom-drawn and elevated apps can require human interaction. |
| Local data | Dedicated MCPFS, state and explicit sync manifest | Local mirror tested. Real Google Drive transport is operated by the installed Drive client. |
| Track improvement | GitHub CLI account, optional GitHub Issues and Projects, Linear through Codex, Langfuse exporter with readback | Simulated service responses do not establish remote connectivity. |
| Emulation | Windows-only lab using Docker Desktop, persistent disk, local RDP and explicit case exchange | Guest detection exercised. No nested install, boot or lifecycle tests. |
| Platform integration | Richy.cmd, Setup.cmd and PowerShell for Windows | No Linux compositor, phone emulator, voice stack or upstream mirroring. Model clients, shell shortcuts, service sign-ins and updates are user-managed. |

## Keeping this repository independent

Updates come from the Windows project's own origin. Review incoming changes and run regression comparisons before adopting them. There is no updater tied to a personal checkout. Do not copy active session folders, private Git settings, VM disks or account data into source.
