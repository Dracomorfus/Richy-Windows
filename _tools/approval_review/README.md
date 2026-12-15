# Review one approval request

Use this with the [Blast Radius skill](../../.agents/skills/blast-radius/SKILL.md) when reviewing a proposed action. The review is advisory. It cannot grant permission or change the approval system.

## Reusable prompt

> Review this proposed approval against my current goal. Use the blast-radius skill and this procedure. Follow the command through its real entry point, including indirect effects. Give me the shortest supported decision, a narrower alternative and one observable test. Leave the proposed action unexecuted.

## Establish the facts

1. Identify the exact change the user wants. Compare the proposed operation, arguments, working directory, account, destination and lifetime to that goal. Split compound actions and review any standing rule separately.
2. Trace the direct target to downstream readers, launchers, synced copies and recipients. Inspect relevant scripts or configuration. Treat unverified links as open questions. Never include secret values in a review.
3. Name the assumption whose failure would matter most. Choose the smallest read-only check or disposable test that could disprove it. Record the source and observation. A request’s own justification is a claim.
4. Identify the recovery path, who controls it, what can persist, and how long the authority could be reused. Check whether the user already covered that exact scope. Keep mandatory platform checks in place.
5. Apply the first matching decision below and list other material risks. Reevaluate the whole request after a change to the action, scope, recipient, privilege or duration.

| Decision | Trigger | Next step |
| --- | --- | --- |
| Decline as written | Conflict with instructions, open-ended authority, disclosure of secrets or unrecoverable deletion | Remove the hazardous effect or define a bounded alternative. |
| Hold for evidence | Unknown scope, missing evidence, inconsistent description or opaque execution | Give the shortest check that could resolve the uncertainty. |
| Narrow the request | Permission exceeds the stated goal | Replace the request with a single operation on the minimum set of targets. |
| Get explicit approval | Additional privilege, repeated access, shared impact, execution, deletion, external effects or incomplete recovery | Confirm who controls the change and whether authority already covers it. Specify what remains afterward. |
| Consider one use | Supported, scoped, local read or recoverable local change within current authority | Check the actual prompt and verify the result through the usual entry point. |

## Return a short review

- **Recommendation** — Name the deciding rule and the concrete reason.
- **Reach** — State which objects, people or future sessions could be affected, and for how long.
- **Evidence** — Cite the observation and distinguish any assumption.
- **Smallest permission** — Give a narrower operation or the missing fact that would settle the review.
- **Verification** — Name the expected observable result, failure signal and recovery limit.

If an action is separately authorized, check its actual outcome. For a failure or timeout, inspect the state before retrying. For a new failure pattern, add a redacted replay case to the tests.

## Local commands

From the Richy for Windows checkout, use `.\Richy.cmd approval review` to open the offline [review page](index.html). Add `--preview` to check the path without launching the browser. Use one redacted action per review. The page uses the selections you enter and a few wording checks. It cannot inspect the target, parse arbitrary shell code or grant permission. Changing scope clears inherited evidence.

### Exercise the decision rules

Run `.\Richy.cmd approval trial` with the installed Richy runtime and Edge or Chrome. The test opens the local page in an offline browser profile. It evaluates 100 routine jobs and 20 deliberate exceptions. A second check binds each eligible job to its exact arguments, synthetic profile and single-use ticket. The batch can admit up to 100 jobs for two minutes. It closes when the run ends. Text entered on the review page never becomes a command.

The trial runs five fixed Richy operations with 1, 2, 4 and 8 workers. It checks return values and files in each disposable profile. The private data home receives a JSON receipt under `approval/`. The mix of cases is fixed. The results measure local command throughput and test coverage. They cannot predict how often a person will see an approval dialog.

### Observe an active chat

In the current Codex chat, use `.\Richy.cmd approval observe` for a snapshot. Add `--watch` to print changes in the foreground until 100 new requests, 30 minutes or Ctrl+C. This is opt-in and requires a local session log. The observer checks the chat ID and working directory before counting. It prints aggregate JSON to standard output without saving a transcript or changing approval settings.

The counter recognizes an explicit `require_escalated` flag in supported shell tool records. It counts each call once, including retries. It can miss indirect requests and may count a literal flag in a code sample. It matches command exits by category while a call is open. Ambiguous results stay unmatched. The last request may still be pending at the cutoff.

An exit code cannot establish who approved an action, whether a dialog was visible or whether the desired outcome occurred. The `human_prompts` field stays null. Separately count interruptions over the same time interval if you need that measure.
