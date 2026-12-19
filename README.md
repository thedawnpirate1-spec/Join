# Join

Join is a collaborative Kanban board built as an Angular team project. This branch connects the client to a Django REST Framework API backed by SQLite. Guests share a seeded demo board. Each account has a private board and contact directory.

## Sprint 6 verification

The [sprint report](SPRINT_6.md) records the independent review, fixes, limitations and retrospective. The final implementation passed 55 Django tests, 34 Vitest tests and 8 Chromium browser tests on isolated data. See [#42](https://github.com/thedawnpirate1-spec/Join/issues/42) for the closing commit and CI evidence. Physical devices, screen readers and production mail remain unverified.

## Team workspaces

After signing in, use Workspaces in the header to create a team or return to your private board. Each tab remembers its own selection. Board requests with an X-Join-Team header require an active membership. Guests cannot select teams. Changes by other members appear after refreshing.

Open **Workspaces > Manage** to view the roster. The owner and admins can invite people by email or revoke pending links. Sign in with the matching address to preview and accept an invitation. New users can register first and reopen the invitation after confirming their email. Links expire after seven days. A successful resend replaces the previous link.

| Role   | Permissions within one team                                                                                            |
| ------ | ---------------------------------------------------------------------------------------------------------------------- |
| Viewer | Read and search the board, open tasks and see contacts.                                                                |
| Member | Viewer access plus editing tasks, subtasks, positions and contacts. New invitations grant this role upon acceptance.   |
| Admin  | Member access plus managing invitations, switching others between Member and Viewer, and removing members and viewers. |
| Owner  | Admin access plus appointing or removing admins and transferring ownership.                                            |

Choose an action beside a person and select Apply. A transfer makes the former owner a Member and revokes pending invitations. If the owner leaves or deletes their account, the longest-standing remaining Admin or Member takes over and pending invitations are revoked. If only Viewers would remain, transfer ownership explicitly first. The last person must delete the team explicitly or wait for another person to join before deleting their account.

Role changes apply to the next API request. Open team discussions also check membership on focus and once a minute while visible. Refresh open tabs to restore newly granted rights and clear previously loaded data. The API checks the roster version on membership changes and exits. Private boards and guest sessions are independent of team roles.

## Projects and boards

Open **Workspaces** and choose **Private projects** or **Team projects**. Create a project, choose **Add board**, name the board and open it. Each board has its own summary, tasks, subtasks, ordering and contacts. The header shows the selected project and board. Switching boards reloads the app in that tab. **Open private board** and **Open team board** return to the original default boards.

Personal projects belong to the account. Team owners and admins can create, rename, archive and restore projects and boards. Team roles apply across all boards. Guests stay on the demo. Archived items retain their names and data. Restore a project before restoring any individually archived boards. Deleting a team or account also removes its archived team or private boards respectively.

The API uses the optional `X-Join-Board` header for board data and checks the selected workspace on each request. An invalid, archived or unrelated board is denied. Omitting the header selects the existing default board. Refresh open tabs after another person makes changes.

Run Django migrations through 0012 before starting this version. Existing teams keep their previous owner and all other participants start as Members. The Sprint 1 CGI demo upgrade alone does not install team tables.

## Task discussions

Open a team task on the board to read comments. Use **Load more comments** for longer discussions. To reply, type in **Add a comment**, then press Tab and Enter or select **Post comment**. Viewers can read only. Reopen the task to see new replies from others.

Choose **@ Mention** to tag someone from the current team. Use Tab and Enter to select a person or Escape to cancel. Compare the role and membership number when names match. Select a tag to remove it before posting. If a teammate leaves before you post, review the draft and select mentions again. Mentions appear on the comment. New mentions create in-app notifications for the selected teammates. Earlier mentions are preserved without sending historical notifications.

Drafts stay in the open discussion after a failed post. Copy any unsent text before closing the dialog, editing the task or switching boards. If the connection drops during submission, check for your comment before sending it again.

## Team comment API

Use `GET` or `POST /api/join/tasks/{id}/comments/` with `X-Join-Team` and, for a project board, `X-Join-Board`. All team roles can read. Owners, admins and members can post JSON such as `{"text":"Ready for review"}` with the usual session and CSRF token. Text is trimmed and must contain 1-2,000 characters. Render it as plain text. The server selects the author and checks the task against the active board. Posting leaves the task version unchanged.

Optionally include `mention_ids` with up to 100 positive membership IDs from the selected team's `people` list. The server verifies all IDs during the write. A missing or unrelated membership returns HTTP 409 without saving the comment. Duplicates and self references are omitted. Plain text alone never selects anyone.

A successful post returns HTTP 201 with `id`, `text`, `author` (display name), `created_at` and `mentions` (membership ID and current display name). Leaving the team removes the corresponding mention links. Rejoining does not restore them. GET returns up to 30 entries in `results`, oldest ID first. Pass `next_after` as `?after=...` for later comments or `previous_before` as `?before=...` for earlier comments. Use one cursor per request. Deleting the task or team removes comments. Deleting an account replaces its author attribution with "Deleted user" while preserving the original text.

## Notifications

Open the bell in the header to see mentions across your teams. **Mark as read** keeps you on the current board. **Open task** checks the destination team and board before marking the item read, then opens the mentioned comment in this tab. The task can still become unavailable after acknowledgement. Save any edits first. The list refreshes when opened, on window focus and once a minute while visible. Read changes refresh other open tabs in browsers supporting BroadcastChannel. No email is sent.

## Posting limits

Each signed-in author can post 20 new comments and deliver 200 mentions across all teams and boards in a rolling 60 seconds. A comment accepts at most 100 membership IDs. Repeated recipients and self-mentions do not consume additional deliveries. A plain comment only needs a free comment slot.

HTTP 429 rejects the entire post. `Retry-After` gives the delay in seconds until both limits allow it, assuming no further posts. Keep the dialog open to retain your text and mentions. Select **Post comment** yourself when it becomes available. Closing the dialog or switching boards discards the draft. An unchanged retry reuses its request ID. A previously committed, authorized replay is free, even at the limit.

Apply migration `0013_comment_charges` before using this version. SQLite workers share the same database and IMMEDIATE write transaction. The limits are constants in `backend/board/comment_limits.py`. Each charge stores the author, timestamp and delivery count. Expired charges are pruned on the author's next successful new post. Deleting a task does not refund usage. Deleting the account removes its charges.

## Notification API

A comment POST can include a UUID `request_id`. Reuse it for retries of the same text and mentions on that task. The first request returns 201 and a matching retry returns 200 with the same comment. Each selected membership receives one notification in the comment transaction.

`GET /api/join/notifications/` returns the signed-in recipient's unread count and up to 20 visible items, newest first. Pass `next_before` as `?before=...` for older entries. `POST /api/join/notifications/{id}/read/` checks access again, marks that item read and returns its team, board, task and comment IDs. The list includes team and board IDs for destination checks. The board ID is null on the default team board. Both operations exclude archived boards and projects. Task deletion or departure removes the linked notifications. Rejoining starts with a new membership.

## Task activity

Open a task and expand **Activity** below the details and team discussion. Each entry shows the actor, the change and the local date and time. Positions in the dialog start at 1. Use **Load older activity** for earlier events. Reopening the section or selecting **Refresh activity** fetches the latest page. There is no background polling for history.

## Task activity API

Signed-in users can read the history of an accessible task with `GET /api/join/tasks/{id}/activity/`. Send the same team and board headers as for the task. Viewers can read. Guest sessions have no history. Each request reads the current data, newest event first. Pass `next_before` as `?before=...` for older pages of up to 20 events. Restart at the first page to see new activity.

Send each task ID only once in a bulk move to `POST /api/join/tasks/positions/`. A repeated ID rejects the entire request with HTTP 400. A successful task creation records `created`. A status or zero-based position change records `moved`, including rows shifted by a bulk reorder. Unchanged rows and text edits produce no event. History begins with migration 0012, without guessed events for existing tasks. Events use the current display name, show "Deleted user" after account deletion and disappear with the task. No task text, comments or account details are copied into events.

## Existing installations

Take a consistent SQLite backup before switching. The former `members` records have no owner. They remain intact as a private archive in the database, inaccessible through Join. Existing accounts start empty. No ownership is inferred and no rows are moved. Never roll back to the shared-board API against this database, as that would reopen the archive.

## Guest demo

The first guest login starts a 24-hour window without deleting existing data. The first guest login at or after the deadline restores the three example tasks, their subtasks and Alex's contact. Logins inside the window do not extend it. A reset affects all guests, including open tabs. Reload the board if a card has disappeared. Only use sample data. Private boards are unaffected.

## Local development

Use Node.js 24 and Python 3.14. Run these commands from the repository root in PowerShell.

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt
$env:JOIN_LOCAL = "1"
.venv/Scripts/python backend/manage.py migrate
.venv/Scripts/python backend/manage.py runserver 127.0.0.1:8000
```

Open another terminal and run the client.

```sh
npm ci
npm start
```

Open http://localhost:4200/join/ and select Guest log in. Angular proxies /api/join/ to Django. On Linux and macOS use .venv/bin/python and export JOIN_LOCAL=1 in the backend shell.

## Account mail

New members choose a password after opening the confirmation link. Existing accounts keep their login. To request a new link, repeat signup after one minute. Password recovery starts at Forgot password. Both links expire after one hour.

With JOIN_LOCAL=1 Django prints messages to the development console. Keep these links private. Playwright uses its own in-memory mailbox on loopback. The test inbox exists only in e2e/server.py.

Before any release set JOIN_PUBLIC_URL to the canonical HTTPS client URL including /join. Configure JOIN_FROM_EMAIL, JOIN_SMTP_HOST, JOIN_SMTP_PORT (default 587 with STARTTLS), JOIN_SMTP_USER and JOIN_SMTP_PASSWORD in the private service environment. Verify delivery to an authorized mailbox and monitor delivery failures before enabling signups. This branch has only been tested with local mail. A successful request alone does not confirm delivery.

## Verification

```powershell
$env:JOIN_LOCAL = "1"
.venv/Scripts/python backend/manage.py test board
.venv/Scripts/python backend/manage.py makemigrations --check --dry-run
npx vitest run
npm run build -- --base-href /join/
```

Activate the Python environment in the test shell so that `python` resolves to the interpreter with Django installed. After building, run `npx playwright install chromium --only-shell` once and `npm run test:e2e`. Playwright starts an isolated Django server on 127.0.0.1:8766 with a temporary SQLite file. It serves the production bundle at /join/ and never needs production credentials.

## Hosting under /join/

Serve the contents of dist/Join/browser/ at /join/ with a fallback to /join/index.html for Angular routes. Keep the backend outside the web root. Install backend/requirements.txt in a virtual environment. Leave JOIN_LOCAL unset and configure the service environment before running migrations.

- JOIN_SECRET_KEY holds a persistent random secret.
- JOIN_DATABASE points to a persistent SQLite file in a writable directory with regular backups.
- JOIN_HOSTS contains comma-separated hostnames.
- JOIN_HTTPS_ORIGINS contains the corresponding HTTPS origins, including the scheme.

Run python manage.py migrate from backend/ and supervise python -m waitress --listen=127.0.0.1:8000 board.wsgi:application from that directory. Forward /api/join/ over the same HTTPS host before the SPA fallback, preserving the Host header and request path. An anonymous GET to /api/join/auth/session/ should return JSON with a null name.

The initial migration creates the schema and the second seeds the guest board. Existing Supabase accounts and records require a separate migration.

## Existing Hetzner CGI installation

The [CGI entry point](deploy/join.cgi) and the migration script share [the hosting configuration](backend/board/hosting.py), which is specific to the portfolio host. For another installation, change the allowed hosts and trusted HTTPS origins there. Keep the application package in ~/join-release and the vendor libraries and persistent state in ~/join-private outside the document root. Do not copy a seed database over live state.

The configuration reads `~/join-private/state/mail.json` with the keys `host`, `port`, `user`, `password`, `from` and `reply_to`. It refuses to start if a value is missing or, on POSIX, if the file is readable by group or others (use `chmod 600`). Account, verification and invitation mails name the controller, link the privacy policy and set Reply-To. Expired invitations, unconfirmed sign-ups older than one day and expired sessions are deleted at most once per hour on sign-in or sign-up.

The entry point requires a fully migrated database and fails closed otherwise. To upgrade, stop the old release from writing (switch the document root to the new release, which refuses requests until migrated) and run `python3 ~/join-release/join-migrate.py <label>` over SSH with a new label. It takes a process lock, writes a verified SQLite backup to `state/before-<label>.sqlite3` and applies all pending migrations. It refuses to reuse an existing backup name. Rolling back means switching the document root back and restoring that backup, which discards everything written after the migration, so decide within a short, agreed window. The old demo-only upgrade is retained for migration tests.

Run `python backend/check_concurrent_guests.py` to test simultaneous logins. On Linux this also checks the upgrade and the snapshot against a disposable database.
