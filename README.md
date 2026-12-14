# Richy for Windows

Richy gives an AI coding client a Windows workspace it can pick up again after a long task. It records sourced corrections, recovers only the current conversation, coordinates work in separate Git worktrees and checks results in the Windows desktop.

This is an independent Windows edition derived from [Richy-Omarchy](https://github.com/Dracomorfus/Richy-Omarchy/tree/43f3b19ad8403cdf0178ff19e770455f09686666). It has its own history and release path. The project includes no personal workspace history, automatic upstream sync, phone emulator or transcription stack.

## First run

Use Windows 11 x64 with Git, GitHub CLI and Python 3.12 or later. A GitHub account and a dedicated, absolute **data home** are required. The basic runtime uses the Python standard library, Windows PowerShell and Windows UI Automation. Install missing tools from a PowerShell terminal, then reopen the terminal.

```powershell
winget install --id Git.Git -e
winget install --id GitHub.cli -e
winget install --id Python.Python.3.13 -e
```

From the root of your Git checkout run the following. If using a source archive, extract it and run `git init -b main` first. Use a clone for updates and worker claims.

```powershell
.\Setup.cmd --home "$env:USERPROFILE\RichyData"
.\Richy.cmd skills
.\Richy.cmd regress --offline
.\Richy.cmd show report
```

Setup opens GitHub CLI sign-in if needed. Omitting `--home` prompts for a path. For scripted setup with an existing GitHub session use `.\Richy.cmd setup --home PATH`. The setup checks the signed-in account with a read-only API request. The GitHub token stays with the CLI. A standalone data home is mandatory even when issues, traces and sync are all disabled. Setup leaves virtualization alone.

## Start an agent

Install and authenticate your chosen command-line client. The default launcher uses Codex. For a different client select a provider once, then start a new session from the repository.

```powershell
.\Richy.cmd integrations --provider codex
.\Richy.cmd start
```

| Provider | Requirements | Session recovery |
| --- | --- | --- |
| `codex` | Codex CLI and an authenticated session | Review the [project hook](.codex/hooks.json) in the trusted checkout. It supplies the current packet on compact or resume. |
| `claude` | Claude Code CLI | Launcher supplies a session UUID. Run resume manually if the client has no hook. |
| `opencode` | OpenCode 2.5+ in the 2.x series with standalone and mini commands | Select `--model provider/model` and use manual resume. |
| `grok` | OpenCode with a configured xAI model | Use the exact `--model xai/grok-...` listed by your client. |

Use `--model default` to remove a pinned model. Provider and model selections persist per clone. Client availability and authentication depend on your machine. The Windows regression suite exercises argument generation with simulated providers. A live provider turn is a separate check.

## Connect MCP

Run `.\Richy.cmd setup --mcp-config` to print a ready-to-copy local server entry. Add `--desktop` to that command to include Windows UI and Show Me. Merge only the printed server entry in the client. If using the Codex CLI, register the desktop-enabled server from the checkout with the following command instead.

```powershell
$runtime = (.\Richy.cmd setup --mcp-config | ConvertFrom-Json).mcpServers.'richy-windows'.command
codex mcp add richy-windows -- $runtime -X utf8 "$PWD\richy.py" mcp --desktop
codex mcp list
```

Restart the client and test `files_list`. Use `computer_use` with `action=windows` to identify a visible window. Enable desktop access only for a trusted local client. The server uses newline-delimited JSON-RPC over stdio with no listening port.

| Tools | Scope |
| --- | --- |
| `files_list`, `files_read`, `files_create` | Relative paths under MCPFS. UTF-8 text up to 256 KiB. Creation refuses an existing file. |
| `state_get`, `state_set`, `resume` | Sourced corrections and the current chat packet. If the process has no chat identity, resume returns unbound. |
| `github_issue`, `vm_plan` | Read one issue with GitHub CLI, or inspect Windows hardware without starting Docker. |
| `computer_use`, `show_me` | Opt-in [Windows UI Automation](.agents/skills/computer-use/SKILL.md), window screenshots and [native presentations](.agents/skills/show-me/SKILL.md). |

## Daily work

Start at [AGENTS.md](AGENTS.md). Files in the selected home are separate from source. Use a stable task ID. A checkpoint points to the selected fields, so a correction after compaction wins over earlier prose.

```powershell
.\Richy.cmd checkpoint --task demo --goal "Check a result" --done "Started" --next "Measure" --evidence "Request"
.\Richy.cmd state set demo count 3 --source "Checked output"
.\Richy.cmd resume
.\Richy.cmd show flow --title "Feature delivery" --steps Claim Develop Verify Review
.\Richy.cmd status
```

Chat IDs normally come from your agent. For a manual PowerShell trial set `$env:RICHY_CHAT_ID = [guid]::NewGuid().ToString()` before the first checkpoint and keep that terminal open. A new conversation gets its own identity. A history listing alone cannot bind another chat. See [the work contract](02_work/CONTEXT.md) and [memory guide](memory/CONTEXT.md).

| Location | Contents |
| --- | --- |
| `HOME\MCPFS` | Working files available to MCP |
| `HOME\state`, `HOME\03_handoff\records`, `HOME\memory\entries` | Task facts, private chat pointers, handoffs and notes |
| `HOME\workers`, `HOME\regression`, `HOME\show`, `HOME\tests` | Local worker facts, comparisons, views and test receipts |
| `%LOCALAPPDATA%\RichyWindows` | Machine binding, sync manifest, local worker checkouts and optional VM setup |
| Git common directory | Per-clone provider, tracker and worker settings |

Here `HOME` means the data home selected during setup. For disposable tests only, set `RICHY_HOME` and `RICHY_LOCAL` to separate private directories.

## Google Drive sync

This optional adapter uses an existing **Google Drive for desktop** folder. Choose a dedicated private folder on each machine and let Drive finish downloading it. Prefer mirrored, locally available files. Your data is stored as ordinary files visible to anyone with access to that Drive folder. Never put secrets there.

```powershell
.\Richy.cmd setup --drive "G:\My Drive\RichySync"
.\Richy.cmd sync
.\Richy.cmd sync --apply
```

Use the path your machine actually mounts. The first command selects a location, the second previews the transfer, and the third applies it. Work on one machine at a time. Wait for the Drive client to finish, then repeat the preview and apply steps on the other machine. The adapter verifies the local mirror only. It cannot confirm cloud delivery.

Only MCPFS, shared state, handoff records and memory entries are eligible. Dot files, lock files and common key formats are skipped. Changes on both sides or one-sided deletions stop the sync. Resolve both copies manually. No deletion is propagated. Disable with `.\Richy.cmd setup --drive off`. Save VM disks, credentials and unrelated files elsewhere.

## Your own repository

The distribution repository is guarded against publishing worker claims. For collaborative work create your own empty private GitHub repository and set it as the only origin. Review source and history before pushing. Keep the data home outside version control. The [worker guide](02_work/workers/CONTEXT.md) covers literal path claims, separate worktrees, interruption, review and integration. Worker claims are shared through Git even if issue reporting is off.

## Track improvements

Offline regressions work without Linear or Langfuse. Use a baseline UUID for a comparison. Missing previous cases fail the check.

```powershell
.\Richy.cmd regress --offline
.\Richy.cmd regress --offline --compare YOUR_RUN_UUID
.\Richy.cmd improve
.\Richy.cmd show report
```

Choose `setup --tracker github` for Issues on your own GitHub origin. Optionally add `--project NUMBER` for a private GitHub board. For Linear, connect your Linear account in Codex, then choose `setup --tracker linear`. It uses the Codex app-server connection. Use `setup --tracker none` to disconnect reporting. Publishing a regression comment is explicit via `regress --issue ID`.

Langfuse is a separate opt-in. Use the Python interpreter shown by `setup --mcp-config` to install [the optional SDK](requirements-langfuse.txt) with `-m pip install -r requirements-langfuse.txt`. Supply `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and an HTTPS `LANGFUSE_BASE_URL` in the regression process environment using your secret manager. Keep secrets out of the data home. Run `setup --langfuse` and `setup --verify`. Run `regress` without `--offline` to send test labels, checksums, timings and outcomes and verify the remote spans and scores. Disable with `setup --no-langfuse`. See [test evidence and sharing](tests/CONTEXT.md).

## Windows testing

Run `.\Richy.cmd test-use run windows` on a signed-in Windows desktop. For a recorded regression include `--desktop` on the baseline and its comparison. The test creates a disposable form and selects a temporary file in Explorer. Leave the session visible during the test.

On a **physical Windows 11 PC only**, review [Windows lab setup](.agents/skills/windows-vm/SKILL.md). The optional Docker lab uses a persistent disk, a small exchange folder, loopback-only console and RDP, and CPU and memory limits with headroom for both host and engine. It starts on demand and supports pause, resume and graceful stop. Inspect the budget with `.\Richy.cmd vm plan`. The lab requires [KVM-capable Docker Desktop](https://github.com/dockur/windows) and a Windows license. Never install or launch it inside an existing guest.

## Verification scope

The initial port was exercised on Windows 11 with Python 3.13 and Windows PowerShell 5.1. Verified operations include the real desktop fixture, Explorer selection, compaction replay, local Git claims and conflict detection. Drive folder exchange and optional service responses have local tests. A live cloud round trip, authenticated model sessions and physical-host Docker lifecycle still need separate checks. See [workflow compatibility](COMPATIBILITY.md).

Original code is available under [MIT](LICENSE). Bundled skills retain their own license files.
