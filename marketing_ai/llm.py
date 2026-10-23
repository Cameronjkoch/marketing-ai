"""Thin wrapper around the Claude API used by every agent.

Two call shapes:
  research()   free-text answer plus the URLs it cited, optionally with web search
  structured() JSON that matches a schema, via structured outputs

Both opt into server-side refusal fallbacks so a declined request is retried
on Anthropic's recommended fallback model instead of failing the run.
Every call's token usage is tallied so the dashboard can show cost per run.
"""
import json
import threading

import anthropic

from . import config

FALLBACK_BETA = "server-side-fallback-2026-07-01"
WEB_SEARCH_TOOL = {"type": "web_search_20260209", "name": "web_search", "max_uses": 6}

# $ per million tokens (input, output). Web search is billed per search.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
WEB_SEARCH_PRICE = 10.00 / 1000

_client = None
_usage_lock = threading.Lock()
_usage = {"input": 0, "output": 0, "searches": 0, "calls": 0}


class AgentError(RuntimeError):
    pass


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        # Org-level keys need a workspace header. Workspace-scoped keys don't.
        headers = {"anthropic-workspace-id": config.WORKSPACE_ID} if config.WORKSPACE_ID else None
        _client = anthropic.Anthropic(default_headers=headers)
    return _client


def reset_usage():
    with _usage_lock:
        for k in _usage:
            _usage[k] = 0


def usage_summary() -> dict:
    with _usage_lock:
        u = dict(_usage)
    price_in, price_out = PRICES.get(config.MODEL, PRICES["claude-opus-5-5"])
    u["cost_usd"] = round(
        u["input"] / 1e6 * price_in + u["output"] / 1e6 * price_out + u["searches"] * WEB_SEARCH_PRICE, 4)
    u["model"] = config.MODEL
    return u


def _record(response):
    usage = response.usage
    searches = 0
    if getattr(usage, "server_tool_use", None):
        searches = usage.server_tool_use.web_search_requests or 0
    with _usage_lock:
        _usage["input"] += (usage.input_tokens or 0) + (usage.cache_read_input_tokens or 0) \
            + (usage.cache_creation_input_tokens or 0)
        _usage["output"] += usage.output_tokens or 0
        _usage["searches"] += searches
        _usage["calls"] += 1


def _create(**kwargs):
    try:
        response = _get_client().beta.messages.create(
            model=config.MODEL,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            cache_control={"type": "ephemeral"},
            **kwargs,
        )
    except anthropic.AuthenticationError as e:
        raise AgentError("Invalid or missing ANTHROPIC_API_KEY. Check your .env file.") from e
    except anthropic.RateLimitError as e:
        raise AgentError("Rate limited by the Claude API. Wait a minute and rerun.") from e
    except anthropic.APIStatusError as e:
        raise AgentError(f"Claude API error {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise AgentError("Could not reach the Claude API. Check your internet connection.") from e
    _record(response)
    return response


def _check_stop(response):
    if response.stop_reason == "refusal":
        detail = response.stop_details.explanation if response.stop_details else ""
        raise AgentError(f"Claude declined this request. {detail}".strip())
    if response.stop_reason == "max_tokens":
        raise AgentError("Response was cut off at max_tokens. Ask for fewer items per run.")


def _text(response) -> str:
    return "".join(b.text for b in response.content if b.type == "text").strip()


def _cited_urls(response) -> list[str]:
    """URLs the answer cited, or if it cited none, the search results it read."""
    cited, read = [], []
    for block in response.content:
        for c in getattr(block, "citations", None) or []:
            url = getattr(c, "url", None)
            if url and url not in cited:
                cited.append(url)
        if block.type == "web_search_tool_result" and isinstance(block.content, list):
            read += [r.url for r in block.content if getattr(r, "url", None) and r.url not in read]
    return cited or read


def research(system: str, prompt: str, web: bool = False, effort: str = "medium") -> tuple[str, list[str]]:
    """Returns (answer text, URLs the answer cited)."""
    if config.mock_mode():
        return f"[mock research] {prompt[:120]}", []

    messages = [{"role": "user", "content": prompt}]
    tools = [WEB_SEARCH_TOOL] if web else []
    text, urls = "", []
    # Web search can pause a long turn. Resume it a few times before giving up.
    for _ in range(4):
        response = _create(
            max_tokens=16000,
            system=system,
            messages=messages,
            tools=tools,
            output_config={"effort": effort},
        )
        _check_stop(response)
        text += _text(response)
        urls += [u for u in _cited_urls(response) if u not in urls]
        if response.stop_reason != "pause_turn":
            return text, urls
        messages.append({"role": "assistant", "content": response.content})
    raise AgentError("Web research kept pausing. Try again later.")


def structured(system: str, prompt: str, schema: dict, effort: str = "medium") -> dict:
    if config.mock_mode():
        return _mock_from_schema(schema)

    response = _create(
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
    )
    _check_stop(response)
    return json.loads(_text(response))


def _mock_from_schema(schema: dict, name: str = "value"):
    """Fake data shaped like the schema so the pipeline and dashboard can be tested for free."""
    kind = schema.get("type")
    if kind == "object":
        return {k: _mock_from_schema(v, k) for k, v in schema.get("properties", {}).items()}
    if kind == "array":
        return [_mock_from_schema(schema["items"], name) for _ in range(2)]
    if kind == "boolean":
        return False
    if kind in ("integer", "number"):
        return 1
    if "enum" in schema:
        return schema["enum"][0]
    return f"[mock {name}] sample text for testing the dashboard"
