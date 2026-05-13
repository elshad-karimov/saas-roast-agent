"""Thin wrapper around the Anthropic SDK with adaptive thinking + caching + JSON output."""

from __future__ import annotations

import json
import os

import anthropic

from .prompts import REPORT_SCHEMA, SYSTEM_PROMPT, build_mode_instruction

MODEL = "claude-opus-4-7"
MAX_TOKENS = 16_000


def _ensure_key() -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. Export it or add it to a .env file."
        )


def _get_client() -> anthropic.Anthropic:
    _ensure_key()
    return anthropic.Anthropic()


def call_claude(
    *,
    system: str,
    project_bundle: str | None,
    instruction: str,
    schema: dict,
    client: anthropic.Anthropic | None = None,
    max_tokens: int = MAX_TOKENS,
) -> dict:
    """Run one Claude call with adaptive thinking, structured JSON output, and
    prompt caching on the (system + project bundle) prefix when a bundle is given.

    Streams to avoid HTTP timeouts at high max_tokens. Returns parsed JSON.
    """
    client = client or _get_client()

    if project_bundle is not None:
        content = [
            {
                "type": "text",
                "text": project_bundle,
                "cache_control": {"type": "ephemeral"},
            },
            {"type": "text", "text": instruction},
        ]
    else:
        content = [{"type": "text", "text": instruction}]

    with client.messages.stream(
        model=MODEL,
        max_tokens=max_tokens,
        thinking={"type": "adaptive"},
        output_config={
            "effort": "high",
            "format": {"type": "json_schema", "schema": schema},
        },
        system=[
            {
                "type": "text",
                "text": system,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        messages=[{"role": "user", "content": content}],
    ) as stream:
        final = stream.get_final_message()

    text_block = next((b for b in final.content if b.type == "text"), None)
    if text_block is None:
        raise RuntimeError(
            f"Claude returned no text block. stop_reason={final.stop_reason}"
        )

    try:
        return json.loads(text_block.text)
    except json.JSONDecodeError as e:
        raise RuntimeError(
            f"Claude returned invalid JSON: {e}\nRaw output:\n{text_block.text}"
        ) from e


def run_review(project_bundle: str, mode: str) -> dict:
    """Single-agent review (Phase 1)."""
    return call_claude(
        system=SYSTEM_PROMPT,
        project_bundle=project_bundle,
        instruction=build_mode_instruction(mode),
        schema=REPORT_SCHEMA,
    )
