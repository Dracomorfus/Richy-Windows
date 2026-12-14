# Coordinate optional parallel coding

Use [your own private origin](../../README.md#your-own-repository) for shared work. Claims publish branch names, paths, issue IDs and worker names to that remote even with tracking off. For the public download, work in the current checkout without publishing.

Start with an everyday request or a planned brief. When independent edits would benefit from running together, name the issue, literal repo-relative files or directories, and an acceptance check for each worker. Workers edit and test in isolated worktrees. The coordinator owns commits, pushes, integration, issue updates, and handoffs.

Check `.\Richy.cmd setup --check` for the tracker. Use `GH-12` or `12` for GitHub issue 12 in the selected origin, a team ID such as `DEMO-42` for Linear or `TASK-1` for a job without a tracker. Use the canonical `GH-12` when looking up worker state. Existing IDs remain readable after a switch. Never translate an old ticket into a different provider's numeric issue.

The coordinator saves checked issue facts as they arrive using the [task state commands](../../memory/CONTEXT.md). Name the relevant fields in each worker brief so the worker can look them up directly. Workers save their own observations with `.\Richy.cmd state --local set ISSUE FIELD VALUE --source EVIDENCE` inside their checkout. On retry, that checkout retains its observations. During review, run `.\Richy.cmd state --local keys ISSUE` and `.\Richy.cmd state --local get ISSUE FIELD` there. Verify relevant findings before recording them in coordinator state.

## Claim and run

Check `.\Richy.cmd workers capacity` before allocating work. The report groups active claims by worker and lists the reservations, paths and last updates across issues. Claimed, running, review and interrupted work each hold one slot until integrated or released. The estimate is advisory. It does not enforce a concurrency limit. Unknown capacity is reported as null. Use `--slots N` for one report, or `.\Richy.cmd setup --slots N` to store a limit. Set the saved limit to 0 to clear it.

From the coordinator's checkout on up-to-date `main`, reserve paths before starting either worker. Each claim pins the current `HEAD`. This PowerShell example captures the full claim IDs from JSON.

```powershell
$issue = 'TASK-1'
$claims_id = (.\Richy.cmd workers claim --issue $issue --worker claims --path tests/test_worker_claims.py | ConvertFrom-Json).id
if ($LASTEXITCODE) { throw 'First claim failed' }
$run_id = (.\Richy.cmd workers claim --issue $issue --worker runner --path tests/test_workflow.py | ConvertFrom-Json).id
if ($LASTEXITCODE) { throw 'Second claim failed' }
```

The shared registry on `origin` (`refs/heads/richy/claims`) rejects an active claim on the same path, a parent, or a child across issues and clones. On conflict, use `.\Richy.cmd workers list` to find the owner, then rescope or wait. If origin is unavailable, resume after connectivity returns.

```powershell
# Run each command in its own terminal with the corresponding ID to work in parallel.
.\Richy.cmd workers run $claims_id --task 'Test sibling claims. Run the claim tests.'
.\Richy.cmd workers run $run_id --task 'Test missing evidence. Run workflow tests.'
.\Richy.cmd workers list --issue $issue
```

## Review and integrate

On success the coordinator's `run` command checks scope, commits the edits, pushes the worker branch, and records its exact commit as `result` in state `review`. Find each checkout in the printed `Worktree:` line or `git worktree list`. In each worktree inspect `git status --short` and `git diff "$base" "$result"` using the two SHAs from its claim. Verify the acceptance check.

Once both results pass review, merge those exact commits in the coordinator's `main` checkout. Run the combined tests and push before closing either claim. `finish` verifies the reviewed commit is an ancestor of remote `main`.

```powershell
$rows = .\Richy.cmd workers list --issue $issue | ConvertFrom-Json
foreach ($id in @($claims_id, $run_id)) {
    $row = $rows | Where-Object { $_.id -eq $id -and $_.state -eq 'review' }
    if (!$row.result) { throw 'Missing review commit' }
    git merge --no-edit $row.result
    if ($LASTEXITCODE) { throw 'Review merge failed' }
}
.\Richy.cmd regress --offline
if ($LASTEXITCODE) { throw 'Review failing cases' }
git push origin main
if ($LASTEXITCODE) { throw 'Push failed' }
.\Richy.cmd workers finish $claims_id
.\Richy.cmd workers finish $run_id
```

## Interruptions and reporting

Manage each claim from the reserving clone. Its per-claim lock is shared by linked worktrees while the coordinator is running. A failed run normally records `interrupted` and retains edits. If a known supervisor crash leaves `running`, confirm the process has stopped, set `id` to the affected claim's full ID, and run `.\Richy.cmd workers recover "$id"`. A held lock blocks recovery. Claims never expire automatically.

Inspect the retained worktree. Resume with `.\Richy.cmd workers run "$id" --task "$brief"` using the remaining task and check as `brief`. Use `.\Richy.cmd workers submit "$id"` for a clean result the coordinator already committed there. To abandon a claimed, interrupted, or review job, use `.\Richy.cmd workers release "$id" --reason 'Scope moved to a follow-up'`. Release frees the paths and keeps the worktree and edits.

With issue publishing enabled, each claim and state change updates the **Richy worker claims** comment through the coordinator's connected account. Confirm that sharing the paths, branches and release reasons with that issue's audience is authorized. If publishing fails, the claim stays recorded on origin. Check `.\Richy.cmd setup --verify` and retry with `.\Richy.cmd workers sync --issue "$issue"`. Verify the final state and result commit or release reason. Use `.\Richy.cmd workers report --issue "$issue"` to inspect the report without publishing. With no tracker selected, claims still require origin and produce no issue comments.

## Project status

When a [private project is configured](../../README.md#track-improvements), the coordinator adds the issue to the board and checks GitHub's response after changes. A new reservation goes to **Todo**. Running, interrupted or review work keeps the issue **In Progress**. **Done** requires all its recorded claims to be integrated with result commits. A release alone cannot complete an issue. Check any released claims manually before closing mixed work. A GitHub workflow may close issues moved to Done. The coordinator leaves archived items, conflicting custom statuses and closed work requiring a backward move for manual review. A board failure leaves the Git claim intact. Retry with the same worker sync command.
