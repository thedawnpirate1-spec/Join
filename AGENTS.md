# Join working agreements

Communicate in German. Keep updates brief, explain blockers promptly and
distinguish local changes, published commits and deployments.

## Sprint workflow

- Read the current sprint plan and ticket first. Check the actual branch,
  remote tip and working tree. Use a dedicated sprint branch and small,
  independently reviewable commits. Preserve unrelated edits.
- Reproduce defects locally and add focused regression coverage. Use
  disposable databases and simulated mail. Include guest, account, team,
  role and board boundaries, retries, concurrent requests, data retention,
  keyboard and mobile behavior where relevant.
- Before each push, run the focused tests and use the local Join pre-push
  hook for the full isolated suite followed by independent Claude Code
  review of the exact outgoing commit. Verify the hook is installed.
  Never bypass it. Stop on failures, unavailable review or unresolved
  blockers. Repeat tests and review after any change.
- Record base and candidate SHAs, tests, findings and disposition. After
  transfer, verify and link both green GitHub jobs for that branch and SHA
  before the next change. Close only verified tickets. Check that the
  milestone counters match the individual issue states.
- At sprint close, review the cumulative diff with Claude Code, reproduce
  findings, document limitations and carry unfinished work forward.
  Keep proposals distinct from confirmed defects and completed work.
- Keep master, draft PR #2 and live hosting unchanged until explicitly
  authorized. No real mail, production data changes or deployment during
  ordinary sprint work. Never include secrets or real user data in reviews.

## Product decisions

Keep the guest board shared. Refresh it on the next guest login after 24
hours. Preserve private account boards and the private archive of legacy
ownerless data. Keep project and team access checks on the server.
