import os

from . import django_bridge  # noqa: F401

from django.conf import settings
from django.contrib.staticfiles.handlers import ASGIStaticFilesHandler
from django.core.asgi import get_asgi_application
from starlette.types import Receive, Scope, Send

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "myproject.settings")
django_app = get_asgi_application()
if settings.DEBUG:
    django_app = ASGIStaticFilesHandler(django_app)

from .server import mcp  # noqa: E402

mcp_app = mcp.streamable_http_app()
MCP_PREFIXES = ("/mcp", "/.well-known/oauth-protected-resource")


async def application(scope: Scope, receive: Receive, send: Send) -> None:
    """Aiguille MCP vers le serveur et les autres requêtes vers Django."""
    if scope["type"] == "lifespan" or scope.get("path", "").startswith(MCP_PREFIXES):
        await mcp_app(scope, receive, send)
    else:
        await django_app(scope, receive, send)
