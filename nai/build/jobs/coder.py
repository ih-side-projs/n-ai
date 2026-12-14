"""The coder runner used by the SS-BUILD ``implement`` and ``integrate`` jobs."""

from __future__ import annotations

from typing import Any


def _run_coder(
    ctx: Any,
    task: str,
    context_files: list[str],
    allow_bash: bool,
    tools_bundle: Any,
) -> str:
    from nai.coder import Coder  # type: ignore

    settings = (ctx.project or {}).get("settings") or {}
    max_steps = int(settings.get("coder_max_steps", 20))
    coder = Coder(
        ctx.client,
        ctx.ws,
        max_steps,
        allow_bash=allow_bash,
        extra_tools=tools_bundle.openai_tools or None,
        tool_runner=tools_bundle.tool_runner if tools_bundle.allowlist else None,
    )
    return coder.run(task, context_files)
