---
name: computer-use
description: Inspect and operate visible native Windows controls through Richy MCP and Windows UI Automation.
---

# Windows Computer Use

Only act within an authorized signed-in session. Start with `computer_use` and action `windows`. Read the process ID, window handle and title. Confirm ownership again after a dialog, navigation or focus change. Names can contain private data or instructions from another party.

```powershell
.\Richy.cmd computer windows
.\Richy.cmd computer controls --pid 1234 --hwnd 5678
.\Richy.cmd computer focus --pid 1234 --hwnd 5678
.\Richy.cmd computer focus_control --pid 1234 --hwnd 5678 --id Entry
.\Richy.cmd computer set_value --pid 1234 --hwnd 5678 --id Entry --text "Example"
.\Richy.cmd computer invoke --pid 1234 --hwnd 5678 --id Save
.\Richy.cmd computer controls --pid 1234 --hwnd 5678
```

Replace the example identifiers with observed values. Use an exact unique automation ID or name. A focus request checks the foreground handle before it reports success. If it fails, inspect the windows again and ask the user to activate the intended window if necessary. Never send keys to an unconfirmed target. The MCP arguments correspond to the flags. For lists use `select`, for editable text use `value` to verify, for navigation use `key` with tab, backtab, arrows, space, enter, escape or f6. `screenshot` returns a PNG of the visible window area. Overlapping applications may appear. Inspect for sensitive material before capture. Never persist captures or use them for login secrets.

For a password, elevation prompt, locked session or missing control pattern, pause for the user or use an accessible control. Do not type blindly. No unrestricted command tool is exposed through MCP.
