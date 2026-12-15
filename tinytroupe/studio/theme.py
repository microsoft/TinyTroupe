"""Shared HTML escaping and artwork for Studio pages and components."""

from base64 import b64encode
from functools import lru_cache
from html import escape

from .files import ASSETS


def e(value):
    return escape(str(value), quote=True)


@lru_cache(maxsize=16)
def artwork(name):
    return "data:image/webp;base64," + b64encode((ASSETS / name).read_bytes()).decode("ascii")


def sticker(name):
    """Embed a decorative studio guide, never a portrait of a participant."""
    return f'<img class="sticker" data-sticker="{name}" src="{artwork(f"stickers/{name}.webp")}" alt="">'
