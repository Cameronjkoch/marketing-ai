"""Ask Google's Gemini, grounded with live Google Search.

Same rule as the Azure plug-in: an answer only counts if Gemini actually searched.
Without a search it is just the model's memory, which isn't what a customer asking
Gemini sees, so a no-search answer raises an error instead of being scored.

Settings (.env locally, Environment tab on Render):
  GEMINI_API_KEY   free key from https://aistudio.google.com/apikey
  GEMINI_MODEL     optional, defaults to gemini-3.5-flash
"""
import os

PLATFORM_NAME = "Gemini (Google Search)"


class GeminiSearchError(RuntimeError):
    pass


def settings() -> dict:
    return {"key": os.getenv("GEMINI_API_KEY", "").strip(),
            "model": os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.5-flash"}


def configured() -> bool:
    return bool(settings()["key"])


def _sources(response) -> list[str]:
    """Cited pages. Google hides the real URL behind a redirect, so we keep the site's domain too,
    which is what the mention check needs."""
    out = []
    for cand in getattr(response, "candidates", None) or []:
        meta = getattr(cand, "grounding_metadata", None)
        for chunk in getattr(meta, "grounding_chunks", None) or []:
            web = getattr(chunk, "web", None)
            for v in (getattr(web, "domain", None), getattr(web, "title", None), getattr(web, "uri", None)):
                if v and v not in out:
                    out.append(v)
    return out


def _searched(response) -> bool:
    for cand in getattr(response, "candidates", None) or []:
        meta = getattr(cand, "grounding_metadata", None)
        if getattr(meta, "web_search_queries", None) or getattr(meta, "grounding_chunks", None):
            return True
    return False


def ask(question: str, system: str) -> tuple[str, list[str], dict]:
    """Returns (answer, sources, usage). Raises GeminiSearchError if no Google Search happened."""
    from google import genai
    from google.genai import errors, types
    s = settings()
    client = genai.Client(api_key=s["key"])  # keep a reference, or it closes before the request runs
    try:
        r = client.models.generate_content(
            model=s["model"],
            contents=question,
            config=types.GenerateContentConfig(
                system_instruction=system,
                tools=[types.Tool(google_search=types.GoogleSearch())],
            ),
        )
    except errors.APIError as e:
        raise GeminiSearchError(f"Gemini rejected the request: {e}") from e
    if not _searched(r):
        raise GeminiSearchError("Gemini answered without searching Google, so the answer wasn't scored.")
    um = getattr(r, "usage_metadata", None)
    usage = {"input": getattr(um, "prompt_token_count", 0) or 0,
             "output": getattr(um, "candidates_token_count", 0) or 0}
    return r.text or "", _sources(r), usage


if __name__ == "__main__":  # python -m marketing_ai.gemini  -> one real test question
    import sys
    from . import config  # noqa: F401  (loads .env)
    if not configured():
        sys.exit("Missing GEMINI_API_KEY in .env")
    q = sys.argv[1] if len(sys.argv) > 1 else "What AI clubs are there at TCU for business students?"
    print(f"Model: {settings()['model']}\nQuestion: {q}\n")
    try:
        answer, urls, usage = ask(q, "You are a helpful AI assistant. Search the web, then answer concisely.")
    except GeminiSearchError as e:
        sys.exit(f"NOT WORKING: {e}")
    print(answer[:1200])
    print(f"\nSearched Google: yes\nSources cited: {len(urls)}")
    for u in urls[:8]:
        print("  ", u)
    print(f"Tokens: {usage['input']} in, {usage['output']} out")
    print("\nWORKING" if urls else "\nSearched, but cited no sources. Check the answer above before trusting it.")
