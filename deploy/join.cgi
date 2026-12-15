#!/usr/bin/python3
import os
import sys
from pathlib import Path
from wsgiref.handlers import CGIHandler


def serve():
    os.umask(0o077)
    private = Path.home() / "join-private"
    release = Path.home() / "join-release"
    if not (release / "board" / "wsgi.py").is_file():
        raise RuntimeError("Missing private Join installation")
    state = private / "state"
    key = state / "secret"
    database = state / "join.sqlite3"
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
    )
    sys.path[:0] = [str(release), str(private / "vendor")]
    from board.wsgi import application

    from board.release import require_current_schema
    require_current_schema()
    CGIHandler().run(application)


if __name__ == "__main__":
    serve()
