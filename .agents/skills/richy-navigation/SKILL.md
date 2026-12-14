---
name: richy-navigation
description: Identify the Windows desktop, guest or file workspace before navigating, testing or sending input.
---

# Richy Navigation

Run `.\Richy.cmd vm plan` to inspect hardware without starting Docker. Confirm the intended machine and session. Windows shortcuts sent to the physical desktop can operate the wrong app when RDP loses focus. Prefer running Computer Use inside the target session. Never start another guest from there.

Use MCPFS for workspace files. For visible UI use [Computer Use](../computer-use/SKILL.md). For a user presentation use [Show Me](../show-me/SKILL.md). For an isolated test read the [lab guide](../windows-vm/SKILL.md).

| Destination | Route |
| --- | --- |
| Recover this chat | `.\Richy.cmd resume` |
| Latest handoff | `.\Richy.cmd status` |
| Task fields | `.\Richy.cmd state keys TASK` |
| File Explorer | Win+E, Alt+D, enter the path, Enter |
| Next control or pane | Tab, Shift+Tab or F6 |
| Activate or cancel | Enter, Space or Esc |
| Switch apps | Alt+Tab, then confirm the new foreground handle |

Read the focused label before an action. Verify the selected item or changed control afterward. Keep host, lab and replay results separate.

## Optional tray

Check `.\Richy.cmd launcher status` for custom shortcuts and registration conflicts. Use `.\Richy.cmd launcher menu` to start the quick menu. Defaults are Ctrl+Alt+Space for the menu, Ctrl+Alt+Shift+R for a fresh CLI session and Ctrl+Alt+Backtick to summon or minimize the drop-down. Use Ctrl+M inside the menu for model selection. A model change applies to new sessions. Keep the drop-down in its own window. See [interaction checks](../../../02_work/launcher.md).
