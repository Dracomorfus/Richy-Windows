# A keyboard-first Windows launcher

The user can start a new conversation in one keypress or return to an ongoing one without losing terminal scrollback. A small WPF command menu provides discovery. The model client still owns input, output, tools and consent.

## Design decisions

- The [ChatGPT Classic companion window](https://help.openai.com/en/articles/9982051-using-the-chatgpt-windows-app) makes a small surface available by shortcut and explains shortcut conflicts. Richy leaves Alt+Space available and separates opening the menu from starting a chat.
- [Claude quick entry](https://support.claude.com/en/articles/12626668-use-quick-entry-with-claude-desktop-on-mac) provides a familiar keyboard interaction on macOS. Richy uses the Windows launcher for that interaction. It has no global clipboard capture.
- [Windows Terminal actions](https://learn.microsoft.com/en-us/windows/terminal/customize-settings/actions) support a built-in Quake window. For a dedicated Richy session, [Terminal command-line options](https://learn.microsoft.com/en-us/windows/terminal/command-line-arguments) open a separate window in focus mode with an application-independent title. This keeps the user's Quake setup intact. The drop-down uses 92% of the pointer monitor's work width and 58% of its height, aligned to the top. Windows handles minimize and restore. The tray keeps the handle, process and thread identifiers and process start time in the local launcher's `dropdown.json`. It checks the Terminal window class and owner before reusing that handle, even when the active tab title changes. A closed or stale window triggers a fresh title search. The file contains no chat content.
- [RegisterHotKey](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-registerhotkey) with MOD_NOREPEAT listens only for the configured chords. A hidden message window and a named mutex keep one tray per checkout and local profile. [NotifyIcon](https://learn.microsoft.com/en-us/dotnet/api/system.windows.forms.notifyicon) supplies a direct menu and quit action. This avoids polling the keyboard and registering system-wide hooks.

## Verify in an unlocked Windows session

1. In a disposable configured checkout run `.\Richy.cmd launcher menu` and `.\Richy.cmd launcher status`. Verify the menu, PID, registration results and visible keyboard focus. Try an assigned chord in a second test instance and verify that it reports the conflict.
2. Use Ctrl+M, choose an installed client, and change the model. Confirm that an invalid ID leaves the field editable and the prior setting unchanged. Save an accepted ID and reopen the menu. Verify the next start uses the saved setting.
3. Use the drop-down shortcut. Enter unsent sample text. Toggle twice and verify the same handle and unsent input. Switch tabs or change the title, restart the tray and verify another toggle still restores the original window. Close only the disposable window and verify the next toggle starts a fresh one. Use the new chat key and confirm a separate window. Do not send test text to a model unless authorized.
4. Quit the tray and verify `launcher status` reports it stopped. Close only the synthetic terminals. Use `regress --offline --desktop` for reproducible WPF control checks. A native model login, multi-monitor placement, sign-in startup and remote-desktop keyboard forwarding require separate observations.
