# Richy for Windows

Richy gives an AI coding client a Windows workspace it can pick up again after a long task. It records sourced corrections, recovers only the current conversation, coordinates work in separate Git worktrees and checks results in the Windows desktop.

This is an independent Windows edition derived from [Richy-Omarchy](https://github.com/Dracomorfus/Richy-Omarchy/tree/43f3b19ad8403cdf0178ff19e770455f09686666). It has its own history and release path. The project includes no personal workspace history, automatic upstream sync, phone emulator or transcription stack.

## First run

Use Windows 11 x64, a GitHub account and a dedicated data folder. **[Download the ZIP](https://github.com/Dracomorfus/Richy-Windows/archive/refs/heads/main.zip)**, choose **Extract All** in Explorer and double-click **Setup.cmd** inside the extracted folder. The native setup window opens with Windows PowerShell. Keep the terminal open until setup finishes.

1. If prompted, choose **Install tools** and review the [WinGet](https://learn.microsoft.com/en-us/windows/package-manager/winget/install) prompts. Richy uses Git, GitHub CLI, Python 3.12+, Node.js and FFmpeg. Richy reads the updated Windows PATH after each installation, so you can continue in the same window.
2. For a ZIP download, choose **Download and continue** to clone the current public release from GitHub under `%LOCALAPPDATA%\Programs\Richy-Windows`. Setup opens in the new checkout. Keep that folder. If it already exists, open its trusted `Setup.cmd` directly.
3. Choose **Sign in to GitHub** if GitHub CLI is signed out. Complete the prompts in the terminal and browser. Select a private folder such as `%USERPROFILE%\RichyData` outside the checkout. Changing the folder later leaves existing data where it is.
4. Choose a client. Leave the model blank for its default or enter an exact model ID. Grok requires an `xai/grok-...` ID. Leave **Install missing tools** checked for a new machine. **Save and verify** checks GitHub and the data folder. The installer creates a private Python environment under `%LOCALAPPDATA%\RichyWindows\runtime` and installs the client locally if missing.
5. Choose **Sign in to client** if needed, then **Start Richy** to chat in the CLI. **Add to Start and run at sign-in** enables the optional tray and shortcuts. Backups, sync, updates, telemetry and virtualization stay opt-in. Use Edge or Chrome for browser checks.

### Manage this PC

Open Manager from the tray’s right-click menu, double-click `Setup.cmd` in your checkout or run `.\Richy.cmd manage`. GitHub, Langfuse and Windows VM stay visible above the tabs. Manager checks them when it opens. Choose **Refresh status** to check again or select a card for details.

- **Workspace** shows the selected model, the active GitHub CLI login and the Codex CLI account on this PC. You can start a chat, sign in to your AI client, change the assistant’s name or edit the saved client and data folder. **Check setup** verifies GitHub and the folder.
- **Connections** compares the active GitHub CLI login with the saved account and flags mismatches. For Codex, Manager uses [the local account check](https://developers.openai.com/codex/app-server/) to show the ChatGPT email when available, API key mode or sign-in status. This check sends no chat prompt and never displays a key. Refresh after switching accounts outside Manager. Manager tests Langfuse authentication only when tracing is enabled. It sends no traces. VM status describes the local lab container. Checking it leaves the VM and Docker engine as they are.
- **Tray & shortcuts** shows all three configured shortcuts, including the drop-down (Ctrl+Alt+Backtick by default), and lets you start the tray or run it at sign-in. **Remove tray** removes this copy’s shortcuts and stops the tray. Existing chats and files remain available.

### Choose a name

Setup asks if you would like to change Richy's name. Keep **Richy** or try a name like **Nova**. The teal icon previews the first letter as you type. Choose **Save and verify** to finish setup. Existing installations offer the choice once in Manager or on the next interactive chat start.

Run `.\Richy.cmd manage` and choose **Change name** at any time. **Use Richy** restores the default when you save. A name can contain up to 24 characters and must start with a letter. Spaces, numbers, apostrophes and hyphens are welcome.

The name is stored in your Windows profile. It appears in Manager, the tray, Start shortcuts, new terminal titles and generated reports. New chats send the name to your selected AI client. Existing chats, folder paths, keyboard shortcuts and the `Richy.cmd` command stay the same. For scripted setup, add `--name "Nova"` or `--name Richy` to skip the question.

### Terminal installation

If you already have Git, clone directly and preview dependencies before opening the same window.

```powershell
git clone https://github.com/Dracomorfus/Richy-Windows.git
cd Richy-Windows
.\Setup.cmd --plan
.\Setup.cmd
```

After installation, `.\Richy.cmd start` runs the main CLI. An interactive first start with no workspace opens the setup window. For a text-only guide, install the tools, sign in with `gh auth login`, then run `.\Richy.cmd setup --install --guide`. That route also offers optional backup connections. For apps that support local MCP servers, [connect Richy’s tools](#connect-mcp). The app manages its own chat and sign-in.

For scripted installation use `.\Setup.cmd --install --provider codex --home "$env:USERPROFILE\RichyData"`. Put `--install` first. Append `--workspace` for the Google libraries. If you already manage dependencies, use `.\Richy.cmd setup --home PATH` inside the clone.

```powershell
.\Richy.cmd setup --check
.\Richy.cmd skills
.\Richy.cmd regress --offline
.\Richy.cmd show report
```

### Find a file or skill

Use `.\Richy.cmd locate "brief.txt"` to find a file or `.\Richy.cmd locate "show-me"` to look up a skill. Richy searches the selected data home's MCPFS folder first. It matches filenames, `NAME.md` and `NAME\SKILL.md` at any depth, ignoring case. It lists all matching paths so you can choose between duplicates.

If there are no matches, Richy checks `.agents\skills\NAME\SKILL.md`. If both searches miss, it asks for a location. Lookup stays local and leaves files unopened. The `.\Richy.cmd skills` command still lists only the bundled skills.

### Review a web interface

Ask [UI & Web Designer](.agents/skills/web-designer/SKILL.md) to simplify a page or check an interaction. Try “Use $web-designer to review the save flow on a narrow screen and verify keyboard access.” Run `.\Richy.cmd locate web-designer` to see which copy Richy finds. The [optional browser check](.agents/skills/web-designer/SKILL.md#verify-through-use) runs locally with Node.js and Edge or Chrome.

## Start an agent

Choose or change a command-line client. The default launcher uses Codex. For a different client select a provider once, then start a new session from the repository.

```powershell
.\Richy.cmd integrations --provider codex
.\Richy.cmd integrations --login
.\Richy.cmd integrations --account
.\Richy.cmd start
```

For new interactive Codex chats, automatic approval review is off by default. To opt in on this PC, run `.\Richy.cmd setup --codex-auto-review` and start a new chat. To return to on-request approval, run `.\Richy.cmd setup --no-codex-auto-review`.

Automatic review uses Codex's workspace-write sandbox. Richy asks Codex to include only the configured `MCPFS` folder as an additional writable directory. It skips that grant for a `RICHY_HOME` override or a redirected folder such as a symlink or junction. Review can still deny an operation. Workers, other clients and global Codex settings stay unchanged.

| Provider | Requirements | Session recovery |
| --- | --- | --- |
| `codex` | Codex CLI and an authenticated session | Review the [project hook](.codex/hooks.json) in the trusted checkout. It supplies the current packet on compact or resume. |
| `claude` | Claude Code CLI | Launcher supplies a session UUID. Run resume manually if the client has no hook. |
| `opencode` | OpenCode 2.5+ in the 2.x series with standalone and mini commands | Select `--model provider/model` and use manual resume. |
| `grok` | OpenCode with a configured xAI model | Use the exact `--model xai/grok-...` listed by your client. |

Use `--model default` to remove a pinned model. Provider and model selections persist per clone. Client availability and authentication depend on your machine. `integrations --account` checks the client's reported status. `.\Richy.cmd integrations --probe` sends a small synthetic prompt from a temporary folder to verify a fresh reply. It can consume provider credit. Use `--provider NAME` and a supported `--model ID` to test a specific client. Richy checks the current process, the saved Windows PATH, standard per-user installations and the CLI included in the Windows Codex app. It makes the selected client available to the session without editing the system PATH. When the Windows desktop app bundles a Codex CLI that supports `--no-daemon`, Richy uses that option for interactive starts. This avoids the shared server’s standalone package requirement. Standalone installs and worker commands keep their usual behavior.

If an older setup cannot find GitHub CLI or Codex, update the installed checkout. For a ZIP installation, use PowerShell in the following folder. Skip the pull if the checkout has local edits or points to an unexpected remote.

```powershell
Set-Location "$env:LOCALAPPDATA\Programs\Richy-Windows"
git status --short --branch
git remote -v
git pull --ff-only
.\Richy.cmd setup --check
.\Richy.cmd integrations --account
.\Richy.cmd start
```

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

For a session-only check, choose **Start tray** in Manager. If `wt.exe` is unavailable, Manager and `.\Richy.cmd launcher status` explain what to check. Install Windows Terminal if the package is missing, enable its **App execution alias** if installed, or restore `%LOCALAPPDATA%\Microsoft\WindowsApps` to your user PATH if the alias exists there. Retry **Start tray** and check for a running tray, a PID and an empty `conflicts` list. Manager only adds sign-in startup when you choose **Add to Start and run at sign-in** and registration succeeds.

If Windows Terminal keeps disappearing, check [WinHance's removal list](https://winhance.net/docs/features/software-apps/windows-apps.html) under **Settings > Background tasks**. If Terminal is listed, choose **Stop keeping removed** for Terminal only. Under **Software & Apps > Windows Apps & Features**, select **Terminal** and click **Install Selected Items** if it is missing. If WinHance is unrelated, use [Microsoft's installation options](https://learn.microsoft.com/en-us/windows/terminal/install). After reopening WinHance or signing in again, check `where.exe wt.exe` and `.\Richy.cmd launcher status`.

If Terminal is ready and only Start or sign-in shortcuts report a Git error, open the Richy folder in PowerShell and run `git rev-parse --path-format=absolute --git-common-dir`. A successful lookup confirms Git can locate the checkout. Retry with `.\Richy.cmd launcher start`. An interrupted lookup alone is no reason to reinstall or clone again.

If another app owns a key, Richy shows the conflict in the menu and leaves the other keys active. Assign another combination using two or three modifiers from Ctrl, Alt and Shift, followed by a letter, digit, Space or Backtick.

```powershell
.\Richy.cmd launcher configure --menu-key Ctrl+Shift+Space --dropdown-key Ctrl+Alt+D --new-key Ctrl+Alt+Shift+N
.\Richy.cmd launcher reset
```

Richy finds the drop-down by its initial title, then remembers the window and verifies its owner on each toggle. Changing tabs or restarting the tray keeps the same window, including unsent input. The shortcut shows the entire Terminal window with its currently selected tab. Closing the window frees the shortcut to launch a new session. After an upgrade, restart the tray. If an earlier version left duplicate chats, review them before closing any you no longer need. [Windows interaction design and testing](02_work/launcher.md) explains the decisions.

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
.\Richy.cmd browser read https://example.org/ --select body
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

## Review an approval request

Run `.\Richy.cmd approval review` to open the [local review page](_tools/approval_review/index.html). Compare a one-time checkpoint with a lasting permission, or enter a redacted request. The page gives a recommendation and a verification plan. It cannot run commands or change Codex settings.

```powershell
.\Richy.cmd approval review --preview
.\Richy.cmd approval trial
.\Richy.cmd approval observe
.\Richy.cmd approval observe --watch
```

The optional trial tests fixed commands in disposable profiles. The observer prints aggregate shell escalation counts from the current Codex chat. It cannot tell who answered a prompt. See [scope, evidence and limits](_tools/approval_review/README.md) before interpreting the results.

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
