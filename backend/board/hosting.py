"""Server configuration shared by the CGI entry point and the one-off migration script. Standard library only."""
import json
import os
import sys
from pathlib import Path

MAIL_KEYS = {"host": "JOIN_SMTP_HOST", "port": "JOIN_SMTP_PORT", "user": "JOIN_SMTP_USER",
             "password": "JOIN_SMTP_PASSWORD", "from": "JOIN_FROM_EMAIL", "reply_to": "JOIN_REPLY_TO"}


def mail_environment(path):
    """Read the owner-maintained mail settings (0600, outside the web root). Missing or incomplete fails closed."""
    if not path.is_file():
        raise RuntimeError("Missing Join mail settings")
    if os.name == "posix" and path.stat().st_mode & 0o077:
        raise RuntimeError("Join mail settings must not be readable by others (chmod 600)")
    values = json.loads(path.read_text(encoding="utf-8"))
    missing = [key for key in MAIL_KEYS if not str(values.get(key, "")).strip()]
    if missing:
        raise RuntimeError("Incomplete Join mail settings: " + ", ".join(missing))
    return {MAIL_KEYS[key]: str(values[key]).strip() for key in MAIL_KEYS}


def configure(home=None):
    """Point Django at the private state and code folders. Returns the database path."""
    home = Path(home or Path.home())
    private, release = home / "join-private", home / "join-release"
    state = private / "state"
    key, database = state / "secret", state / "join.sqlite3"
    if not (release / "board" / "wsgi.py").is_file():
        raise RuntimeError("Missing private Join installation")
    if not key.is_file() or not database.is_file():
        raise RuntimeError("Missing private Join state")
    os.environ.update(
        JOIN_LOCAL="0",
        JOIN_SECRET_KEY=key.read_text(encoding="ascii"),
        JOIN_DATABASE=str(database),
        JOIN_HOSTS="leonlammerich.com,www.leonlammerich.com",
        JOIN_HTTPS_ORIGINS="https://leonlammerich.com,https://www.leonlammerich.com",
        JOIN_CACHE=str(state / "cache"),
        SCRIPT_NAME="",
        **mail_environment(state / "mail.json"),
    )
    for folder in (str(private / "vendor"), str(release)):
        if folder not in sys.path:
            sys.path.insert(0, folder)
    return database
