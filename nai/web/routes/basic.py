"""Health and authentication routes."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse

from ..context import AppContext


def register(app, ctx: AppContext) -> None:
    settings = ctx.settings
    render = ctx.render

    @app.get("/healthz")
    def healthz():
        return {"status": "ok", "database_configured": settings.database_path.is_file()}

    @app.get("/auth", response_class=HTMLResponse)
    def auth_page(request: Request):
        if not settings.bearer_token:
            return RedirectResponse("/", status_code=303)
        return render(request, "auth.html", {"error": None})

    @app.post("/auth")
    async def auth_submit(request: Request):
        if not settings.bearer_token:
            return RedirectResponse("/", status_code=303)
        form = getattr(request.state, "parsed_form", None) or await request.form()
        supplied = str(form.get("token") or "")
        if not supplied or not __import__("hmac").compare_digest(supplied, settings.bearer_token):
            return render(request, "auth.html", {"error": "The token was not accepted."}, status_code=401)
        response = RedirectResponse("/", status_code=303)
        response.set_cookie("nai_auth", settings.bearer_token, httponly=True,
                            secure=request.url.scheme == "https", samesite="strict", path="/", max_age=86400 * 7)
        return response
