"""Ask a GPT model deployed on Azure AI Foundry, with live web search.

This is how we measure "what ChatGPT-style AI says" without an OpenAI account. It is
the same family of models ChatGPT uses, searching the web, but not the ChatGPT app
itself, so results are labeled "ChatGPT models (Azure + web)" and never just "ChatGPT".

An answer only counts if the model actually searched the web. Without a search it
would just be the model's memory, which is not what a customer asking ChatGPT sees.
So a no-search answer raises an error instead of being scored.

Settings (.env locally, Environment tab on Render):
  AZURE_OPENAI_ENDPOINT    e.g. https://your-resource.openai.azure.com (any URL from the deployment page works)
  AZURE_OPENAI_API_KEY     Key 1 from the deployment or resource page
  AZURE_OPENAI_DEPLOYMENT  the deployment name you chose, e.g. gpt-5-mini
"""
import os
from urllib.parse import urlparse

PLATFORM_NAME = "ChatGPT models (Azure + web)"


class AzureSearchError(RuntimeError):
    pass


def settings() -> dict:
    return {"endpoint": os.getenv("AZURE_OPENAI_ENDPOINT", "").strip(),
            "key": os.getenv("AZURE_OPENAI_API_KEY", "").strip(),
            "deployment": os.getenv("AZURE_OPENAI_DEPLOYMENT", "").strip()}


def configured() -> bool:
    s = settings()
    return bool(s["endpoint"] and s["key"] and s["deployment"])


def _client():
    from openai import OpenAI
    s = settings()
    host = urlparse(s["endpoint"] if "://" in s["endpoint"] else "https://" + s["endpoint"]).netloc
    # Azure's v1 API speaks the standard OpenAI protocol, whatever URL form was pasted.
    return OpenAI(base_url=f"https://{host}/openai/v1/", api_key=s["key"], timeout=120)


def _citations(response) -> list[str]:
    urls = []
    for item in getattr(response, "output", None) or []:
        for part in getattr(item, "content", None) or []:
            for ann in getattr(part, "annotations", None) or []:
                url = getattr(ann, "url", None)
                if url and url not in urls:
                    urls.append(url)
    return urls


def ask(question: str, system: str) -> tuple[str, list[str], dict]:
    """Returns (answer, cited URLs, usage). Raises AzureSearchError if no web search happened."""
    from openai import APIError
    try:
        r = _client().responses.create(
            model=settings()["deployment"],
            instructions=system,
            input=question,
            tools=[{"type": "web_search"}],
            tool_choice="required",  # must search, the only tool offered is web search
        )
    except APIError as e:
        raise AzureSearchError(f"Azure rejected the request: {e}") from e
    searched = any(getattr(item, "type", "") == "web_search_call" for item in (r.output or []))
    if not searched:
        raise AzureSearchError("The model answered without searching the web, so the answer wasn't scored.")
    usage = {"input": getattr(r.usage, "input_tokens", 0), "output": getattr(r.usage, "output_tokens", 0)}
    return r.output_text or "", _citations(r), usage


if __name__ == "__main__":  # python -m marketing_ai.azure_gpt  -> one real test question
    import sys
    from . import config  # noqa: F401  (loads .env)
    if not configured():
        sys.exit("Missing AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY or AZURE_OPENAI_DEPLOYMENT in .env")
    q = sys.argv[1] if len(sys.argv) > 1 else "What AI clubs are there at TCU for business students?"
    print(f"Deployment: {settings()['deployment']}\nQuestion: {q}\n")
    try:
        answer, urls, usage = ask(q, "You are a helpful AI assistant. Search the web, then answer concisely.")
    except AzureSearchError as e:
        sys.exit(f"NOT WORKING: {e}")
    print(answer[:1200])
    print(f"\nSearched the web: yes\nSources cited: {len(urls)}")
    for u in urls[:8]:
        print("  ", u)
    print(f"Tokens: {usage['input']} in, {usage['output']} out")
    print("\nWORKING" if urls else "\nSearched, but cited no sources. Check the answer above before trusting it.")
