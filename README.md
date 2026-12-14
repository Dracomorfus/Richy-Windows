# Richy for Windows

Richy gives an AI coding client a Windows workspace it can pick up again after a long task. It records sourced corrections, recovers only the current conversation, coordinates work in separate Git worktrees and checks results in the Windows desktop.

This is an independent Windows edition derived from [Richy-Omarchy](https://github.com/Dracomorfus/Richy-Omarchy/tree/43f3b19ad8403cdf0178ff19e770455f09686666). It has its own history and release path. The project includes no personal workspace history, automatic upstream sync, phone emulator or transcription stack.

## First run

**Windows Terminal is the main interface.** Run `.\Richy.cmd start` in PowerShell to chat through your chosen model client. For an app that supports local MCP servers, [connect Richy's tools](#connect-mcp). A connected app manages its own chat and sign-in. Startup checks, automatic updates and scheduled Drive sync run through the terminal launcher.

Use Windows 11 x64, a GitHub account and a dedicated data folder outside the clone. Install Git first if needed with `winget install --id Git.Git --exact`. From PowerShell run the following commands.

```powershell
git clone https://github.com/Dracomorfus/Richy-Windows.git
cd Richy-Windows
.\Setup.cmd --plan
.\Setup.cmd
```

The plan previews dependencies. The interactive setup offers to install missing Git, GitHub CLI, Python 3.12+, Node.js and FFmpeg using [WinGet](https://learn.microsoft.com/en-us/windows/package-manager/winget/install). Accept the install option for the full guided flow. It creates a private Python environment under `%LOCALAPPDATA%\RichyWindows\runtime` and installs the chosen model client locally if missing. Use Microsoft Edge or Chrome for browser checks. If a newly installed program is missing from PATH, reopen the terminal and rerun setup.

Sign in using GitHub CLI and the model client's own login. Choose a data folder such as `C:\Users\YOURNAME\RichyData`. Pick **none** to skip backups. GitHub identity and a data home are required even with all optional features disabled. Setup leaves virtualization alone.

For scripted installation use `.\Setup.cmd --install --provider codex --home "$env:USERPROFILE\RichyData"`. Put `--install` first. Append `--workspace` for the Google libraries. If you already manage dependencies, use `.\Richy.cmd setup --home PATH` inside the clone.

```powershell
.\Richy.cmd setup --check
.\Richy.cmd skills
.\Richy.cmd regress --offline
.\Richy.cmd show report
```

## Start an agent

Choose or change a command-line client. The default launcher uses Codex. For a different client select a provider once, then start a new session from the repository.

```powershell
.\Richy.cmd integrations --provider codex
.\Richy.cmd integrations --login
.\Richy.cmd integrations --account
.\Richy.cmd start
```

| Provider | Requirements | Session recovery |
| --- | --- | --- |
| `codex` | Codex CLI and an authenticated session | Review the [project hook](.codex/hooks.json) in the trusted checkout. It supplies the current packet on compact or resume. |
| `claude` | Claude Code CLI | Launcher supplies a session UUID. Run resume manually if the client has no hook. |
| `opencode` | OpenCode 2.5+ in the 2.x series with standalone and mini commands | Select `--model provider/model` and use manual resume. |
| `grok` | OpenCode with a configured xAI model | Use the exact `--model xai/grok-...` listed by your client. |

Use `--model default` to remove a pinned model. Provider and model selections persist per clone. Client availability and authentication depend on your machine. `integrations --account` checks the client's reported status. `.\Richy.cmd integrations --probe` sends a small synthetic prompt from a temporary folder to verify a fresh reply. It can consume provider credit. Use `--provider NAME` and a supported `--model ID` to test a specific client. Richy can find the CLI included in the Windows Codex app even when it is absent from PATH.

## Keyboard and tray

The optional Richy tray gives you three ways into the same CLI. Run `.\Richy.cmd launcher menu` for a trial. It needs Windows Terminal (`wt.exe`), Windows PowerShell and a configured checkout. The launcher uses your chosen model and normal Richy start sequence. It leaves Windows Terminal profiles and existing key bindings alone.

| Shortcut | Result |
| --- | --- |
| **Ctrl+Alt+Shift+R** | Start Richy immediately in a new Windows Terminal window |
| **Ctrl+Alt+Space** | Show or dismiss the quick menu on the pointer's screen |
| **Ctrl+Alt+Backtick** | Open the drop-down chat, minimize it or return to the same running session |
| **Ctrl+M** in the menu | Choose a provider and model for future chats |
| **↑ / ↓**, **Enter**, **Esc** | Navigate, run a command, go back or dismiss the menu |

Use the key below Esc on a US keyboard for Backtick. The tray's **R** icon may be under hidden icons. Click it for the menu or right-click for direct actions and **Quit Richy tray**. Quitting releases the shortcuts. Running terminal sessions remain available on the taskbar.

**Choose model** shows the current selection. Choose a provider, pick a recent model or type an ID, and select **Save for new chats**. Codex suggestions come from its local visible-model cache when available. Claude also offers aliases. OpenCode uses `provider/model` and Grok needs `xai/grok-...`. The selector saves your preference in the same clone used by `integrations`. Use `integrations --account` or `--probe` to check access. Saving doesn't close or change a running chat.

```powershell
.\Richy.cmd launcher install --startup
.\Richy.cmd launcher status
```

The first command adds a Start menu link and runs the tray at sign-in for the current Windows user. Interactive setup also offers this choice. Use `launcher install` without `--startup` for just the Start menu link and the current session. `launcher stop` exits the tray, `launcher start` restarts it, and `launcher uninstall` removes the links created by this clone. Restart the tray after updating launcher files or switching data homes.

If another app owns a key, Richy shows the conflict in the menu and leaves the other keys active. Assign another combination using two or three modifiers from Ctrl, Alt and Shift, followed by a letter, digit, Space or Backtick.

```powershell
.\Richy.cmd launcher configure --menu-key Ctrl+Shift+Space --dropdown-key Ctrl+Alt+D --new-key Ctrl+Alt+Shift+N
.\Richy.cmd launcher reset
```

Keep the drop-down in its own single-tab window. Richy identifies it by its dedicated title. Renaming the tab or switching tabs can cause a later toggle to open another session. A minimized session is still running. Closing the terminal ends it. [Windows interaction design and testing](02_work/launcher.md) explains the decisions.

## Connect MCP

Run `.\Richy.cmd setup --mcp-config` to print a ready-to-copy local server entry. Add `--desktop` to that command to include Windows UI, Show Me and browser tools. Merge only the printed server entry in the client. If the Codex CLI is on PATH, register the desktop-enabled server from the checkout with the following command instead.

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
| `browser` | Opt-in [headless browsing and public API learning](.agents/skills/background-browser/SKILL.md). |

## Show a result or work in the background

Ask **“Show me the page you just made.”** Richy opens that page directly. A bare `show` picks the newest HTML in MCPFS or generated views. Name the file explicitly if several projects are active. Use `--preview` to suppress opening a window.

```powershell
.\Richy.cmd show https://example.org/
.\Richy.cmd show .\index.html
.\Richy.cmd show .\notes.md
.\Richy.cmd show find proposal.pdf
.\Richy.cmd show timeline --steps Design Build Verify
.\Richy.cmd show chart metrics.csv --interactive
.\Richy.cmd show frame clip.mp4 --at 00:00:12
.\Richy.cmd browser read https://example.org/ --select h1
```

Background reads use a fresh headless Edge or Chrome session. A login prompt or HTTP 401/403 hands the original URL to the default browser for the user. The isolated session cannot inherit sign-in. Browser commands support a single exact-text `--click`, CSS selection and `--expect` for delayed content. Use only read-only controls on approved pages.

For a public catalog that loads JSON, try `.\Richy.cmd browser learn https://example.org/catalog --name products` with your actual URL. If several candidates appear, repeat with `--endpoint /api/products`. `browser run products` checks the saved structure and returns fresh data. `browser list` lists recipes and `browser forget products` removes one. Learning accepts an observed same-origin HTTPS GET that also works anonymously, excluding query strings, session cookies, redirects and sensitive fields. Loopback HTTP is supported for tests. Only the public endpoint and field structure are stored locally. A structural change requires explicit review and relearning.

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

## Optional backups and restore

`.\Richy.cmd backup status` shows what's enabled. Connecting a destination does not upload files. Each save creates a separate encrypted snapshot, then downloads it to verify the bytes. Use a long unique passphrase and keep it in a password manager. Recovery requires the passphrase even on a new machine.

Snapshots include MCPFS, state, checkpoints, memory entries and selected model and worker-slot preferences. They use scrypt and AES-256-GCM. The file limit is 23 MiB total, with a 32 MiB serialized limit. Dotfiles, common credential filenames, keys and temporary files are skipped. Keep secrets outside these folders. Third-party login credentials, VM disks, browser recipes, runtime files and repository history are outside the backup scope. Old snapshots remain until you manage them at the provider.

### Separate private GitHub repository

```powershell
.\Richy.cmd backup connect github --repo richy-backup-work --create
.\Richy.cmd backup save github
.\Richy.cmd backup list github
.\Richy.cmd backup restore github SNAPSHOT_NAME --into "$env:USERPROFILE\RichyRecovered"
```

Replace `SNAPSHOT_NAME` with a listed filename. Omit `--create` on another machine using the same account and repository. Richy checks the owner, private visibility, dedicated backup marker and repository identity. Never use this repository as the project origin. GitHub backups are manual. `backup disconnect github` removes the local connection.

Restore always requires a new folder outside the active home and source tree. Check the restored files before switching. To use the verified copy as your home with restored preferences in one step, append `--activate` to the restore command. Activation leaves the previous folder intact and disables automatic sync. Restart Richy after switching.

### Google Workspace Drive

Only a managed Google Workspace identity can enable automatic sync. In your Google Cloud project enable Drive API and create a Desktop OAuth client. Keep the JSON outside the data home. Use the same project, account and passphrase on each machine. Richy verifies the [Google account and hosted domain](https://developers.google.com/identity/openid-connect/openid-connect) and requests [per-file Drive access](https://developers.google.com/workspace/drive/api/guides/api-specific-auth). Your domain administrator may need to approve the app.

```powershell
.\Setup.cmd --install --workspace
.\Richy.cmd backup connect workspace --client C:\Private\desktop.json --domain example.org
.\Richy.cmd backup sync
.\Richy.cmd backup sync --apply
.\Richy.cmd backup auto on
```

Review the preview before applying it. With auto on, `Richy.cmd start` syncs files at launch, every 15 minutes while the session runs and on normal exit. No service runs after exit. Work on one machine at a time. Conflicting edits, one-sided deletions and diverging snapshots stop synchronization for review. No deletion is propagated. Model preferences are restored explicitly, outside automatic file sync.

Use `backup save workspace`, `backup list workspace` and `backup restore workspace SNAPSHOT_NAME --into PATH` for manual snapshots and recovery. OAuth credentials and the optional remembered passphrase are protected for the current Windows user via DPAPI. `backup auto off` removes the remembered passphrase. `backup disconnect workspace` removes local access and leaves remote snapshots in place.

Earlier releases supported `Richy.cmd sync` for manual plaintext folder transfers. This legacy command never runs automatically or verifies an account. Disable the old folder binding with `.\Richy.cmd setup --drive off` before moving to encrypted Workspace sync.

## Tested updates

```powershell
.\Richy.cmd update check
.\Richy.cmd update apply
.\Richy.cmd update status
```

Only trust origins whose code you are willing to run. `update enable` opts into daily checks on `Richy.cmd start` for the configured origin's main branch. `update disable` turns them off. A clean checkout, fast-forward and temporary offline regression pass are required. Candidate tests run under your Windows account with isolated data folders. They are not a security sandbox. Failed post-install checks trigger rollback. Use `update rollback` to return to the previous revision and hold that update. Changes to origin require renewed opt-in. If a candidate requires new dependencies, review them before installing and retrying.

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

The initial port was exercised on Windows 11 with Python 3.13 and Windows PowerShell 5.1. Verified operations include the real desktop fixture, Explorer selection, compaction replay, local Git claims and conflict detection. A live Codex reply and Windows user encryption round trip were verified. Backup, sync and rollback tests use disposable stores. Live cloud transfers, other authenticated models and the physical-host Docker lifecycle need separate checks. See [workflow compatibility](COMPATIBILITY.md).

Original code is available under [MIT](LICENSE). Bundled skills retain their own license files.
