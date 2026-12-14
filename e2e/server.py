"""Run the built Angular app and Django API on an isolated loopback origin."""
import os
import sys
from pathlib import Path
from django.core.servers.basehttp import ThreadedWSGIServer, WSGIRequestHandler

import django
from django.core.management import call_command
from django.core.wsgi import get_wsgi_application
from django.urls import re_path
from django.views.static import serve

root = Path(__file__).resolve().parents[1]
web = root / "dist" / "Join" / "browser"
if not (web / "index.html").is_file():
    raise RuntimeError("Run npm run build first")
sys.path.insert(0, str(root / "backend"))
os.environ.update(DJANGO_SETTINGS_MODULE="board.settings", JOIN_DATABASE="file:join_e2e?mode=memory&cache=shared",
                  JOIN_LOCAL="1", JOIN_HOSTS="127.0.0.1")
django.setup()
from board.urls import urlpatterns


def frontend(request, path):
    return serve(request, path if "." in path else "index.html", document_root=web)


urlpatterns.append(re_path(r"^join/(?P<path>.*)$", frontend))
call_command("migrate", interactive=False, verbosity=0)
# Django keeps the shared memory database alive for the lifetime of this process.
with ThreadedWSGIServer(("127.0.0.1", 8766), WSGIRequestHandler) as server:
    server.set_app(get_wsgi_application())
    server.serve_forever()
