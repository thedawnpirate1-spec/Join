#!/usr/bin/python3
import os
import secrets
import sys
import tempfile
from pathlib import Path
from wsgiref.handlers import CGIHandler


def install_once(path, content):
    """Publish a complete file without replacing state created by another request."""
    if path.exists():
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(content())
    try:
        os.link(temp.name, path)
    except FileExistsError:
        pass
    finally:
        os.unlink(temp.name)


def serve():
    os.umask(0o077)
    private = Path.home() / "join-private"
    if not (private / "board" / "wsgi.py").is_file():
        raise RuntimeError("Missing private Join installation")
    state = private / "state"
    state.mkdir(exist_ok=True)
    key = state / "secret"
    database = state / "join.sqlite3"
    install_once(key, lambda: secrets.token_urlsafe(64).encode("ascii"))
    install_once(database, (private / "seed.sqlite3").read_bytes)
    os.environ.update(
        JOIN_LOCAL="0",
        JOIN_SECRET_KEY=key.read_text(encoding="ascii"),
        JOIN_DATABASE=str(database),
        JOIN_HOSTS="leonlammerich.com,www.leonlammerich.com",
        JOIN_HTTPS_ORIGINS="https://leonlammerich.com,https://www.leonlammerich.com",
        JOIN_CACHE=str(state / "cache"),
        SCRIPT_NAME="",
    )
    sys.path[:0] = [str(Path.home() / "join-sprint1"), str(private / "vendor")]
    from board.wsgi import application

    from board.upgrade_demo import prepare_demo
    prepare_demo(database)
    CGIHandler().run(application)


if __name__ == "__main__":
    serve()
