---
name: diagnosing-bugs
description: Investigate a reported failure or regression whose cause is uncertain. Reproduce the specific symptom, test competing explanations and verify the fix on the affected machine.
license: MIT
---

# Diagnosing bugs

Turn the user's observation into a check that can fail for the same reason. Name the entry point, the expected behavior, and the condition that triggers it. For a window that opens too narrow, measure its edges against the usable display bounds at the same scale. For a failure that happens at login, capture the order of events in the affected boot.

For a Windows UI failure, capture the process and handle of a synthetic fixture, then compare the observed controls and foreground state before and after the action. Run the live desktop case only with an unlocked session.

1. Establish a failing example. Save the smallest useful observation, such as the failing input and exit status, the window geometry, or the timestamped service error. An intermittent failure may need several observations. If reproducing it would disrupt the user's session, start with existing evidence and name any condition you could only approximate.
2. Locate the cause. Choose a probe whose outcome distinguishes the plausible explanations. For example, a compositor reporting a window on the wrong workspace points to placement, while the terminal exiting before a window exists points to startup. Change one relevant input at a time.
3. When a fix is in scope, make the smallest change supported by the observation. Where a regression test can exercise the failing behavior through a real entry point, run it before and after the change. Rerun the original check and remove temporary instrumentation.
4. Report what failed, what explained it, and what the final check observed. If the original condition still needs a cold boot, a different device, or another event, identify that remaining check in the handoff.

## Windows example — Entra join rolls back with `0x8018000A`

Keep diagnosis read-only. Windows can report an existing management enrollment even after a Microsoft Entra join rolls back. Check join and mobile device management (MDM) separately.

1. Compare the attempt time with **User Device Registration** and **DeviceManagement-Enterprise-Diagnostics-Provider** events. In [one reported case](https://github.com/Dracomorfus/Richy-Windows/issues/6), join (105) preceded unjoin (102) and cleanup (110). Check current [Entra join and device health](https://learn.microsoft.com/en-us/entra/identity/devices/troubleshoot-device-dsregcmd) locally in PowerShell. Keep identifiers and raw logs private.

   ```powershell
   dsregcmd.exe /status | Select-String '^\s*(AzureAdJoined|DeviceAuthStatus)\s*:'
   ```

2. Check **Settings > Accounts > Access work or school** and confirm ownership with the administrator. [Another user may already have enrolled the device](https://learn.microsoft.com/en-us/troubleshoot/mem/intune/device-enrollment/troubleshoot-windows-enrollment-errors#error-8018000a-the-device-is-already-enrolled). An absent field or `AzureAdJoined: NO` leaves the MDM question open.
3. If using [IsDeviceRegisteredWithManagement](https://learn.microsoft.com/en-us/windows/win32/api/mdmregistration/nf-mdmregistration-isdeviceregisteredwithmanagement), check the HRESULT on each call. Query registration with a null user buffer first. In the reported case this succeeded and returned true. A second call requesting the user principal name (UPN) failed with `0x80070002`. Discard outputs from failed calls.
4. If evidence conflicts, compare the enrollment ID under `HKLM\SOFTWARE\Microsoft\Enrollments` and `HKLM\SOFTWARE\Microsoft\Provisioning\OMADM\Accounts` with the MDM certificate and the administrator's records. The [all-F placeholder](https://jpintune.github.io/blog/intune/20261001_02/) (`FFFFFFFF-FFFF-FFFF-FFFF-FFFFFFFFFFFF`) can support intentional local policy. Never remove keys, certificates, accounts or tasks on the strength of a GUID or error code. Stop for administrator review if ownership or policy impact is unclear.
5. After an approved repair, verify that the join persists, `DeviceAuthStatus` reports `SUCCESS` when available, and the expected Intune enrollment, certificate and a later sync all agree.

Adapted for local desktop and CLI work from [Matt Pocock’s diagnosing-bugs](https://github.com/mattpocock/skills/blob/de544d8daf3a6da0c6e55fee8b0c136bef0b1b8e/skills/engineering/diagnosing-bugs/SKILL.md). Richy records the result in its existing handoff. [License](LICENSE)
