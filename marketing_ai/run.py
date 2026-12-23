"""Run the marketing agents for one or more clients, in parallel.

    python -m marketing_ai.run --client demo-hvac
    python -m marketing_ai.run --all --agents content ads
    python -m marketing_ai.run --client demo-hvac --mock
    python -m marketing_ai.run --onboard https://example.com --city "Fort Worth, TX"
"""
import argparse
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from . import brand as brands
from . import llm, onboard, store, verify
from .agents import AGENTS


def _run_one(b: brands.Brand, agent: str, run_id: str) -> tuple[str, str, int, str | None]:
    try:
        drafts = AGENTS[agent](b)
        verify.check_drafts(b, drafts)
    except Exception as e:  # one failing agent should not stop the others
        return b.slug, agent, 0, f"{type(e).__name__}: {e}"
    return b.slug, agent, store.add_drafts(b.slug, agent, run_id, drafts), None


def run_agents(slugs: list[str], agents: list[str], log=print) -> dict:
    loaded = [brands.load(s) for s in slugs]
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    jobs = [(b, a) for b in loaded for a in agents]
    n_jobs, n_clients = len(jobs), len(loaded)
    log(f"Run {run_id}: {n_jobs} agent job{'s' if n_jobs != 1 else ''} across "
        f"{n_clients} client{'s' if n_clients != 1 else ''}")

    llm.reset_usage()
    total, failures = 0, []
    with ThreadPoolExecutor(max_workers=min(8, len(jobs))) as pool:
        futures = [pool.submit(_run_one, b, a, run_id) for b, a in jobs]
        for f in as_completed(futures):
            slug, agent, count, error = f.result()
            if error:
                failures.append(f"{slug}/{agent}: {error}")
                log(f"  FAILED  {slug}/{agent}: {error}")
            else:
                total += count
                log(f"  done    {slug}/{agent}: {count} draft{'s' if count != 1 else ''}")

    usage = llm.usage_summary()
    store.add_run(run_id, slugs, agents, total, failures, usage)
    log(f"Estimated cost: ${usage['cost_usd']:.2f} ({usage['calls']} AI calls, "
        f"{usage['searches']} web searches, {usage['model']})")
    return {"run_id": run_id, "drafts": total, "failures": failures, "usage": usage}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Ravenmark")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client", action="append", help="client folder name under clients/ (repeatable)")
    target.add_argument("--all", action="store_true", help="run every client")
    target.add_argument("--onboard", metavar="URL", help="create a new client from their website")
    parser.add_argument("--slug", help="folder name for --onboard (default: from business name)")
    parser.add_argument("--city", default="", help="city for --onboard")
    parser.add_argument("--agents", nargs="+", choices=list(AGENTS), default=list(AGENTS))
    parser.add_argument("--mock", action="store_true", help="fake output, no API calls, no cost")
    args = parser.parse_args(argv)

    if args.mock:
        os.environ["MARKETING_AI_MOCK"] = "1"

    if args.onboard:
        llm.reset_usage()
        onboard.onboard(args.onboard, slug=args.slug or "", city=args.city)
        print(f"Estimated cost: ${llm.usage_summary()['cost_usd']:.2f}")
        return 0

    slugs = brands.list_clients() if args.all else args.client
    result = run_agents(slugs, args.agents)
    print("Review drafts with: python serve.py  ->  http://127.0.0.1:5000")
    return 1 if result["failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
