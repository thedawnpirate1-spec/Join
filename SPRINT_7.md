# Sprint 7 · Reliable team discussions

17–23 December 2026 · Five working days · [Sprint 6 handover](https://github.com/thedawnpirate1-spec/Join/issues/42)

**Goal** — Protect the inbox from excessive posts while letting a member recover a failed submission without losing a draft or notifying anyone twice. Keep the guest inbox boundary under automated test.

**Scope** — Start from `7634b06e203a6f6d0b5bf0e36334979c43506f62` on `feature/sprint-7-reliability`. Work through the two items below in order. The first is a test gap. The second adds a new limit. Neither is a confirmed access breach. Planning does not enable these changes.

## Check-ins

| Day        | Focus                                            | Evidence to bring to the next check-in                                                                       |
| ---------- | ------------------------------------------------ | ------------------------------------------------------------------------------------------------------------ |
| Thu 17 Dec | Confirm scope, branch CI and test baseline       | Record the approved plan, review SHA and both CI jobs.                                                       |
| Fri 18 Dec | Guest inbox test and first accessibility session | Show both denials and the unchanged unread state. Record device and screen-reader coverage separately.       |
| Mon 21 Dec | Agree limits, then implement the server rules    | Show boundary, replay, rollback, concurrency and account-isolation results.                                  |
| Tue 22 Dec | Handle the retry delay in the dialog             | Demonstrate a preserved draft, one successful retry and one delivery per recipient.                          |
| Wed 23 Dec | Retest, review and retrospective                 | Compare the entire sprint with its base in Claude Code. Record findings, fixes, final CI and remaining work. |

At each check-in start with blockers and missing evidence. Compare local and remote SHAs, review the last test and Claude results, then select one next change. Finish or explicitly carry over the current item before starting the next. Reserve the last day for review and repairs.

## 1. Add permanent guest inbox regression coverage

A manual check in Sprint 6 returned HTTP 403 for an active guest. Preserve that behavior in the Django suite. Estimate one small test commit.

- [ ] Create a real notification for a member in a disposable database. Start a guest session with CSRF checks enabled and confirm the demo board is accessible.
- [ ] With that guest, expect HTTP 403 on inbox GET and on the read POST for the existing item. Send a valid CSRF token so a missing token cannot explain the denial. Check that the responses contain no notification data.
- [ ] Reload the record and verify it is unread. Sign in as the recipient, confirm the unread count and mark it read successfully.
- [ ] Run the focused notification tests and the full review checklist below.

## 2. Limit comment and mention bursts without losing drafts

Comment posting currently has no dedicated rate limit. Estimate three small changes, each with tests. Keep normal reads and existing discussion permissions working.

### A. Server policy and retries

Implement and unit-test the policy in isolation. Connect it to the local request path only in B, alongside the fixture changes.

- [ ] Confirmed for larger teams on 17 December: 20 new comments and 200 recipient deliveries per signed-in author across all boards in a rolling 60 seconds. Count distinct valid recipients per comment after removing self and duplicates. Keep the existing per-comment maximum. One comment may address up to 100 recipients.
- [ ] Preserve authentication, CSRF, board access and validation responses. An authorized identical replay with the same task, author and request ID returns the existing result even at the limit. No second charge or duplicate delivery. A conflicting payload must still fail.
- [ ] Admit an entire valid submission or reject it with HTTP 429 and a positive Retry-After delay in seconds. Use the longer wait when both budgets are exhausted. Reject without saving a comment, mentions or notifications. Confirm reads, other accounts and denied requests leave the author's budget unchanged.

### B. Concurrent writes and integration

- [ ] Share accounting across workers. Verify two simultaneous submissions at the last available slot with separate connections. Test a simultaneous replay, a failed delivery transaction and expiry with a controlled clock. Only committed new work consumes capacity.
- [ ] Exercise team and project boards, separate accounts, revoked access, archived boards and requests without a request ID. Test exactly at, just over and just after the limit for both budgets.
- [ ] Adapt the existing 21-notification and 30-comment pagination fixtures before enabling the limit in the same increment. Keep real posting, pagination and retry assertions. Use isolated setup or controlled time without weakening the production policy. Never push a failing intermediate commit.

### C. Dialog and recovery

- [ ] Explain the wait accessibly. Keep the text, selected mentions and retry identity for the same draft. Allow a manual retry when eligible. Do not send automatically.
- [ ] Verify keyboard and touch recovery, delayed responses, membership changes and closing or switching boards during the wait. No cross-task draft or timer survives. Confirm a single saved comment and one notification per intended recipient.
- [ ] Document final limits, retry semantics and any configuration. Demonstrate ordinary commenting and the delayed retry in the browser.

## First QA session and release boundaries

- [ ] Use local demo accounts. Open a mention, check focus, navigate back, select a teammate, cancel with Escape, rotate the screen and open history. Recheck the wait message after item 2. Record browser, device, assistive technology and observed result.
- [ ] Track Chromium emulation, physical iOS, physical Android and screen-reader checks separately. If hardware or assistive technology is unavailable, mark the check unverified and carry it to the next device session before release.
- [ ] Rehearsing a staging restore, measuring representative load and verifying real mail remain separate pre-release work. Keep PR #2 in draft and master unchanged. No deployment, merge, production data changes or real mail.

## Owner release decision (19 Dec)

The owner decided to release this sprint on 19 December instead of 23 December. Items 1–3 landed in 67a9b22, 62d7881, 6cdbf06 and c091b09. Physical iOS, physical Android and screen-reader checks remain unverified and carry over to the next device session. The release adds privacy and hosting work: password validators, account mail footer with controller and privacy link, removal of the legacy directory entry and other sessions on account deletion, purging of expired invitations, unconfirmed sign-ups and sessions, server mail settings and a locked migration with a verified backup. A maintenance window, a real verification mail and the owner's go-ahead replace the "no deployment, merge or real mail" boundary for this release only.

## Review checklist for every push

1. Confirm the remote base and inspect one local commit including new files. Reproduce the problem or state the expected behavior and add a focused test.
2. Use the local Join pre-push hook on a disposable checkout. Require migration drift check, migration, Django tests, concurrency and upgrade checks, Prettier, Angular build, Vitest and Playwright.
3. Require an independent Claude Code review of the complete outgoing diff against the remote base before transfer. Stop on test failure, unavailable review or a blocking finding. Repeat after any change. Never include credentials or real user data.
4. Record base and candidate SHAs, test evidence, review verdict and disposition separately. Verify both GitHub jobs for the exact branch and commit before the next change. A failed CI run permits only a reviewed repair.
5. At sprint close, review the cumulative diff again, update the README and sprint report, link evidence and assign unresolved work to a future check-in. Close only verified items.
