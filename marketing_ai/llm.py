"""Thin wrapper around the AI model every agent uses: a GPT model deployed on Azure AI Foundry.

Two call shapes:
  research()   free-text answer plus the URLs it cited, optionally with live web search
  structured() JSON that matches a schema, via structured outputs

Settings (.env locally, Environment tab on Render), shared with azure_gpt.py:
  AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY, AZURE_OPENAI_DEPLOYMENT (e.g. gpt-5-mini)

Every call's token usage is tallied so the dashboard can show an estimated cost per run.
"""
import copy
import json
import threading

from . import azure_gpt, config

# Estimated $ per million tokens (input, output), from OpenAI's list prices. Azure's bill is the truth.
PRICES = {
    "gpt-5": (1.25, 10.00),
    "gpt-5-mini": (0.25, 2.00),
    "gpt-5-nano": (0.05, 0.40),
}
WEB_SEARCH_PRICE = 10.00 / 1000  # per search, estimate
EFFORTS = {"minimal": "minimal", "low": "low", "medium": "medium", "high": "high", "xhigh": "high", "max": "high"}

_client = None
_usage_lock = threading.Lock()
_usage = {"input": 0, "output": 0, "searches": 0, "calls": 0}


class AgentError(RuntimeError):
    pass


def model_name() -> str:
    return azure_gpt.settings()["deployment"] or "not set"


def _get_client():
    global _client
    if _client is None:
        if not azure_gpt.configured():
            raise AgentError("The AI model isn't set up. Add AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY "
                             "and AZURE_OPENAI_DEPLOYMENT to the server settings.")
        _client = azure_gpt._client().with_options(timeout=300)
    return _client


def reset_usage():
    with _usage_lock:
        for k in _usage:
            _usage[k] = 0


def usage_summary() -> dict:
    with _usage_lock:
        u = dict(_usage)
    name = model_name()
    price_in, price_out = next((p for m, p in sorted(PRICES.items(), key=lambda x: -len(x[0])) if name.startswith(m)),
                               PRICES["gpt-5-mini"])
    u["cost_usd"] = round(
        u["input"] / 1e6 * price_in + u["output"] / 1e6 * price_out + u["searches"] * WEB_SEARCH_PRICE, 4)
    u["model"] = name
    return u


def add_usage(input_tokens: int, output_tokens: int, searches: int = 0):
    """For calls made outside this file (azure_gpt.ask), so run costs stay complete."""
    with _usage_lock:
        _usage["input"] += input_tokens or 0
        _usage["output"] += output_tokens or 0
        _usage["searches"] += searches
        _usage["calls"] += 1


def _record(response):
    usage = getattr(response, "usage", None)
    searches = sum(1 for item in (response.output or []) if getattr(item, "type", "") == "web_search_call")
    with _usage_lock:
        _usage["input"] += getattr(usage, "input_tokens", 0) or 0
        _usage["output"] += getattr(usage, "output_tokens", 0) or 0
        _usage["searches"] += searches
        _usage["calls"] += 1


def _create(**kwargs):
    import openai
    try:
        response = _get_client().responses.create(model=azure_gpt.settings()["deployment"], **kwargs)
    except openai.AuthenticationError as e:
        raise AgentError("Azure turned down the AI key. Check AZURE_OPENAI_API_KEY in the server settings.") from e
    except openai.NotFoundError as e:
        raise AgentError("Azure couldn't find the AI model. Check AZURE_OPENAI_DEPLOYMENT and AZURE_OPENAI_ENDPOINT.") from e
    except openai.RateLimitError as e:
        raise AgentError("Azure's rate limit for the AI model was hit. Wait a minute and rerun.") from e
    except openai.APIStatusError as e:
        raise AgentError(f"Azure AI error {e.status_code}: {str(e)[:300]}") from e
    except openai.APIConnectionError as e:
        raise AgentError("Could not reach Azure. Check the internet connection and AZURE_OPENAI_ENDPOINT.") from e
    _record(response)
    if response.status == "incomplete":
        why = getattr(response.incomplete_details, "reason", "") if response.incomplete_details else ""
        if why == "content_filter":
            raise AgentError("Azure's content filter blocked this request.")
        raise AgentError("The AI's answer was cut off. Ask for fewer items per run.")
    return response


def _cited_urls(response) -> list[str]:
    urls = []
    for item in response.output or []:
        for part in getattr(item, "content", None) or []:
            for ann in getattr(part, "annotations", None) or []:
                url = getattr(ann, "url", None)
                if url and url not in urls:
                    urls.append(url)
    return urls


def research(system: str, prompt: str, web: bool = False, effort: str = "medium") -> tuple[str, list[str]]:
    """Returns (answer text, URLs the answer cited)."""
    if config.mock_mode():
        return f"[mock research] {prompt[:120]}", []
    response = _create(
        instructions=system,
        input=prompt,
        tools=[{"type": "web_search"}] if web else [],
        reasoning={"effort": "low" if web and effort == "minimal" else EFFORTS.get(effort, "medium")},
        max_output_tokens=32000,
    )
    return (response.output_text or "").strip(), _cited_urls(response)


def _strict(schema: dict) -> dict:
    """OpenAI strict mode wants every object closed and every key listed as required."""
    s = copy.deepcopy(schema)

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "object" and "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node["properties"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(s)
    return s


def structured(system: str, prompt: str, schema: dict, effort: str = "medium") -> dict:
    if config.mock_mode():
        return _mock_from_schema(schema)
    response = _create(
        instructions=system,
        input=prompt,
        reasoning={"effort": EFFORTS.get(effort, "medium")},
        text={"format": {"type": "json_schema", "name": "result", "schema": _strict(schema), "strict": True}},
        max_output_tokens=32000,
    )
    for item in response.output or []:
        for part in getattr(item, "content", None) or []:
            if getattr(part, "type", "") == "refusal":
                raise AgentError(f"The AI declined this request. {part.refusal}".strip())
    try:
        return json.loads(response.output_text)
    except (json.JSONDecodeError, TypeError) as e:
        raise AgentError("The AI returned an answer that wasn't valid JSON. Run it again.") from e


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
