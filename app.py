"""Vercel-compatible ASGI entrypoint."""

from backend.python.app import app

__all__ = ["app"]
