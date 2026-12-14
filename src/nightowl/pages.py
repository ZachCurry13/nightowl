"""HTML pages with the theme filled in."""
import os
import re

from aiohttp import web

from . import __version__
from .webcommon import CFG

STATIC = os.path.join(os.path.dirname(__file__), "static")
THEMES = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "themes"))


def theme_of(cfg) -> tuple[str, str]:
    """Theme name and file; an unknown name falls back to "night"."""
    path = os.path.join(THEMES, cfg.theme + ".css")
    return (cfg.theme, path) if os.path.isfile(path) else ("night", os.path.join(THEMES, "night.css"))


def page_color(path: str) -> str:
    """The theme's --page color, reused for the browser bar and the app splash screen."""
    try:
        with open(path, encoding="utf-8") as f:
            m = re.search(r"--page:\s*(#[0-9a-fA-F]{3,8})", f.read())
    except OSError:
        m = None
    return m.group(1) if m else "#000000"


def render(request: web.Request, filename: str, versioned: bool = False) -> web.Response:
    with open(os.path.join(STATIC, filename), encoding="utf-8") as f:
        html = f.read()
    name, path = theme_of(request.app[CFG])
    html = html.replace("{{VERSION}}", __version__).replace("{{THEME}}", name).replace("{{PAGE_COLOR}}", page_color(path))
    if versioned:   # new address for every release, so a cache (browser or CDN) cannot keep serving old files
        html = html.replace('"/static/', f'"/static/v/{__version__}/').replace('"/themes/', f'"/themes/v/{__version__}/')
    return web.Response(text=html, content_type="text/html")
