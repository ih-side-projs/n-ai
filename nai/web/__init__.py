"""nai.web: SS-WEB - Full control dashboard with approvals, editing, escalation, tools."""

from .app import WebSettings, create_app

__all__ = ["create_app", "WebSettings"]