# Sprint 6 · Team collaboration

[Milestone 7](https://github.com/thedawnpirate1-spec/Join/milestone/7) · [Final review and exact closing SHA](https://github.com/thedawnpirate1-spec/Join/issues/42)

## Outcome

Team members can discuss tasks, mention colleagues and open the relevant comment from the inbox. Viewers can read discussions and receive mentions. Signed-in users can inspect creation and move events on accessible personal and team tasks. Guest boards have neither discussion nor history. Migration 0012 is required. Existing records receive no invented history or retroactive notifications.

This review covers `feature/sprint-6-collaboration` from `2a63c58b46e500c9743b11d703e02c5e6061c001`. The implementation ends at `14b264fa0516445845e873884ed7185e2bf32d1f`. The closing documentation commit and its CI links are recorded separately in #42 so the report does not need to reference its own commit hash. PR #2 stays in draft. No merge, deployment, production migration or external mail was part of this review.

## Independent review and disposition

Claude Code reviewed the cumulative patch through `926be7349dd179acec593c208b5666fc4e554d10` against the sprint base. The static review covered permissions, recipient and archive scope, deletion, migrations, concurrency, retry behavior, keyboard interaction and mobile flows. It found no blocking issue and raised five follow-ups.

| Finding                                    | Local evidence and decision                                                                                                                                                                                                                        |
| ------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Repeated task IDs in a bulk move           | Consecutive versions of the same UUID in two formats returned HTTP 204. The API now rejects the entire batch with 400 before writing. The test verifies both tasks, versions and history.                                                          |
| Read state when the destination disappears | Archiving during project lookup consumed an unread mention. The client now resolves the destination before the read request. The server rechecks access. The browser test archives and restores the board and verifies the mention remains unread. |
| SQLite transaction mode                    | Retained the connection-local deferred inbox read. The existing file-backed concurrency check verifies a snapshot, a second writer reservation and restoration of IMMEDIATE. Keep this check when upgrading Django or SQLite.                      |
| Cross-tab coverage                         | Added unit tests for unrelated messages, retaining the selected board through membership revalidation and clearing the selection before a session reload.                                                                                          |
| Extra keyboard stop                        | Shift+Tab used to focus a static comments section. Removed the stop while retaining the named region. A Chromium test navigates out of and back into the editor.                                                                                   |

## Test evidence

The local pre-push check used separate checkouts, disposable SQLite files and in-memory browser-test mail. Each increment required a separate Claude Code approval on its full patch before transfer. Claude's static findings are distinct from the test results.

| Candidate                   | Django | Vitest | Playwright | CI                                                                                                                                                                                                         |
| --------------------------- | -----: | -----: | ---------: | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `926be73` before #42        |     54 |     32 |          8 | [Backend](https://github.com/thedawnpirate1-spec/Join/actions/runs/49895111492/job/153766145320) · [Build and test](https://github.com/thedawnpirate1-spec/Join/actions/runs/49895111492/job/153766145977) |
| `abb01cf` bulk moves        |     55 |     32 |          8 | [Backend](https://github.com/thedawnpirate1-spec/Join/actions/runs/49898514980/job/153778555928) · [Build and test](https://github.com/thedawnpirate1-spec/Join/actions/runs/49898514980/job/153778555561) |
| `ad17af5` inbox             |     55 |     32 |          8 | [Backend](https://github.com/thedawnpirate1-spec/Join/actions/runs/49900180235/job/153784644393) · [Build and test](https://github.com/thedawnpirate1-spec/Join/actions/runs/49900180235/job/153784645030) |
| `14b264f` tabs and keyboard |     55 |     34 |          8 | [Backend](https://github.com/thedawnpirate1-spec/Join/actions/runs/49901533279/job/153789632019) · [Build and test](https://github.com/thedawnpirate1-spec/Join/actions/runs/49901533279/job/153789631382) |

All rows passed. Checks also covered migration drift, schema upgrade with existing records, simultaneous writes and guest resets, formatting and Angular build. In the local mobile preview, Escape returned focus to the bell and opening a notification focused the target comment.

## Limits and next checks

- The read acknowledgement and browser navigation are separate operations. If access changes after the server accepts the read, the destination still rechecks access and may be unavailable. A read receipt does not prove that the page rendered.
- Role changes are enforced on the next server request. An open team discussion checks on focus and every minute while visible. Reload to restore newly granted rights. History refreshes on request. Drafts are local to the dialog.
- At the first Sprint 7 QA session, repeat keyboard and mention flows with a screen reader and physical iOS and Android devices. The current mobile evidence is Chromium emulation. No screen-reader or physical-device result is claimed.
- Before a release, rehearse migration and restore on a staging copy, measure concurrent polling and writes under representative load, and verify delivery to an authorized mailbox. These release checks remain outside this branch review.

## Retrospective

- Keep small reviewed commits and verify the exact CI SHA before continuing. In #41 a blocked local candidate exposed a pagination error before it reached GitHub.
- Start the next discussion feature with a pending-request test. Change membership, archive a board or close the dialog while a request is in flight, then check the visible state and persisted data separately.
- Keep a cumulative review at sprint end. The individual feature suites passed before the combined review identified the bulk-move and notification edge cases.
