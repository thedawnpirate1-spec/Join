# Join

Join is a collaborative Kanban board built as an Angular team project. This branch connects the client to a Django REST Framework API backed by SQLite. Guests share a seeded demo board. All registered users share a separate board and address book, including names and email addresses.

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

Open http://localhost:4200/ and select Guest log in. Angular proxies /api/join/ to Django. On Linux and macOS use .venv/bin/python and export JOIN_LOCAL=1 in the backend shell.

## Verification

```powershell
$env:JOIN_LOCAL = "1"
.venv/Scripts/python backend/manage.py test board
.venv/Scripts/python backend/manage.py makemigrations --check --dry-run
npx vitest run
npm run build -- --base-href /join/
```

## Hosting under /join/

Serve the contents of dist/Join/browser/ at /join/ with a fallback to /join/index.html for Angular routes. Keep the backend outside the web root. Install backend/requirements.txt in a virtual environment. Leave JOIN_LOCAL unset and configure the service environment before running migrations.

- JOIN_SECRET_KEY holds a persistent random secret.
- JOIN_DATABASE points to a persistent SQLite file in a writable directory with regular backups.
- JOIN_HOSTS contains comma-separated hostnames.
- JOIN_HTTPS_ORIGINS contains the corresponding HTTPS origins, including the scheme.

Run python manage.py migrate from backend/ and supervise python -m waitress --listen=127.0.0.1:8000 board.wsgi:application from that directory. Forward /api/join/ over the same HTTPS host before the SPA fallback, preserving the Host header and request path. An anonymous GET to /api/join/auth/session/ should return JSON with a null name.

The initial migration creates the schema and the second seeds the guest board. Existing Supabase accounts and records require a separate migration.
