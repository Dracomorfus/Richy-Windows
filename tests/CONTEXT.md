# Test by use and compare regressions

Use a disposable case and check the outcome on the intended Windows session. The Windows runner never starts Docker. Keep pass, failure and blocked results distinct. The machine's private data home contains the evidence.

## Local or signed-in Windows

1. Establish a baseline with `.\Richy.cmd regress --offline`. Copy the run UUID. Add a focused failing case before a correction. Include a missing-evidence case when relevant.
2. Run `.\Richy.cmd regress --offline --compare UUID`. Missing earlier cases fail the comparison. Use `--desktop` on both runs for the real Windows surface. It raises a temporary WPF form, inspects it through MCP, checks Unicode editing, selection, a button, screen capture and Explorer selection. Leave that desktop unlocked and idle during the test. If the form loses focus after activation, the case records `interrupted` and the exact `step`. Input stops immediately. The run stays unsuccessful and the comparison excludes that interruption from regressions and recoveries. Let other dialogs finish before rerunning. For desktop alone use `.\Richy.cmd test-use run windows`.
3. Inspect `regression/UUID/report.json` and `check.md`. Use `.\Richy.cmd show report` or `.\Richy.cmd improve`. Failures, exceptions and missing observations require investigation. The report ranks repeatable assertion failures after a passing run. Only `improve --file` requests filing on a private GitHub origin.
4. When enabled, omit `--offline` for Langfuse. A successful trace must read back matching observations and scores. Add `--issue GH-123` or an opted-in Linear identifier only for an authorized issue update. Never share raw UI data, logs, private repositories or file contents. Separate simulated responses from real integration checks.

## Exchange with a lab

On the host stage a precise test using `.\Richy.cmd test-use send --steps "Select example.txt in Explorer and read its file name" --expect "example.txt"`. Exit 3 means pending. Provide the fixture in the dedicated exchange. An operator or guest tester reads the case request, performs the steps and runs `.\Richy.cmd test-use reply PATH_TO_REQUEST_JSON --observed "example.txt" --actions "Selected the file and read the selected name"` in the guest.

The coordinator runs `.\Richy.cmd test-use collect UUID`. Check the recorded steps and actual result. Collection checks the case nonce, exact observation and nonempty actions. The nonce correlates a trusted tester's report with a case. It does not independently prove an action happened. Retry with a fresh ID. No shared file runs automatically.

## Dependencies and isolation

Use the runtime installed by `Setup.cmd --install` and a locally installed Edge or Chrome. The offline suite uses an ephemeral loopback HTTP server, a headless profile, local Git fixtures and synthetic backup stores. It does not sign into providers or publish a backup. The frame test generates a tiny video when FFmpeg is available and checks the missing-tool path otherwise. Run `integrations --probe` separately for an authorized live model turn. Keep test credentials and regression evidence outside the repository.

The desktop suite renders the first-run and returning Manager views with a temporary profile. It checks model hints, edit and cancel without invoking WinGet or logging in. For the complete setup flow, use a disposable Windows account, start Setup.cmd, confirm the chosen data folder and reopen with Richy.cmd manage.

The desktop suite also opens the tray and model selector in a disposable checkout. Install Windows Terminal and enable its wt.exe alias before desktop testing. See [manual shortcut and session checks](../02_work/launcher.md).
