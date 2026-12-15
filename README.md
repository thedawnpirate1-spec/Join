# Join

Join is a collaborative Kanban board built as an Angular team project. This branch connects the client to a Django REST Framework API backed by SQLite. Guests share a seeded demo board. Each account has a private board and contact directory.

## Team workspaces

After signing in, use Workspaces in the header to create a team or return to your private board. Each tab remembers its own selection. Board requests with an X-Join-Team header require an active membership. Guests cannot select teams. Changes by other members appear after refreshing.

The founder can invite an email address under Manage. Open the link with the matching account to preview the team and confirm membership. New users can register first and reopen the invitation after confirming their email. Links expire after seven days. Resending replaces the previous link and the owner can revoke a pending invitation.

All members can edit team tasks, subtasks and contacts. Leaving a team keeps its content available to the others. If the owner leaves, the longest-standing remaining member takes over and pending invitations are revoked. The last member must explicitly delete the team or wait for a new member to join before deleting their account.

Run Django migrations through 0005 before starting this version. The Sprint 1 CGI demo upgrade alone does not install team tables.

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

The [CGI entry point](deploy/join.cgi) is specific to the portfolio host. For another installation, change the allowed hosts and trusted HTTPS origins before deployment. Keep the application package in ~/join-sprint1/board and the vendor libraries, original installation and persistent state in ~/join-private outside the document root. Do not copy a seed database over live state.

The CGI process backs up an existing SQLite installation before adding the demo clock. Its first request checks the schema under a file lock when an upgrade is needed. The backup must pass SQLite quick_check before the migration can proceed. This backup covers the demo migration only. Before a future private-board release, prepare a separate application directory, update the CGI import path and take a fresh backup. If rollback is needed, keep Join offline until a version that enforces private workspaces is available. Do not restore an old snapshot over newer work.

Run `python backend/check_concurrent_guests.py` to test simultaneous logins. On Linux this also checks the upgrade and the snapshot against a disposable database.
