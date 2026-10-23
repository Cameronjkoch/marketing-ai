"""Review dashboard. Nothing gets published until a human approves it here.

    python serve.py   ->  http://127.0.0.1:5000
"""
import csv
import io
import threading
import traceback
import uuid
from collections import Counter

from flask import Flask, Response, abort, redirect, render_template, request, url_for

from . import brand as brands
from . import onboard as onboarding
from . import llm, store, voice
from .agents import AGENTS
from .run import run_agents

app = Flask(__name__)

AGENT_LABELS = {"visibility": "Visibility", "content": "Content", "ads": "Ads"}

# Background jobs (onboarding, agent runs). One at a time so cost tracking stays per job.
_jobs: dict[str, dict] = {}
_job_lock = threading.Lock()


def _start_job(title: str, fn, done_url: str) -> str:
    if any(j["status"] == "running" for j in _jobs.values()):
        abort(409, "Another job is still running. Wait for it to finish.")
    job_id = uuid.uuid4().hex[:8]
    job = {"id": job_id, "title": title, "status": "running", "log": [], "done_url": done_url, "error": ""}
    _jobs[job_id] = job

    def target():
        with _job_lock:
            try:
                result = fn(job["log"].append)
                if callable(done_url):
                    job["done_url"] = done_url(result)
                job["status"] = "done"
            except Exception as e:
                job["status"] = "failed"
                job["error"] = str(e)
                job["log"].append(traceback.format_exc(limit=2))

    threading.Thread(target=target, daemon=True).start()
    return job_id


@app.context_processor
def _globals():
    return {"all_clients": brands.list_clients(), "agents": AGENT_LABELS,
            "current_client": request.view_args.get("slug") if request.view_args else request.args.get("client")}


@app.get("/")
def index():
    f = {k: request.args.get(k) or None for k in ("client", "agent", "status")}
    if "status" not in request.args:
        f["status"] = "pending"
    everything = store.list_drafts(client=f["client"])
    return render_template(
        "drafts.html",
        drafts=store.list_drafts(**f),
        statuses=store.STATUSES,
        counts=Counter(d["status"] for d in everything),
        agent_counts=Counter(d["agent"] for d in everything if d["status"] == "pending"),
        f=f,
    )


@app.post("/draft/<int:draft_id>")
def update_draft(draft_id: int):
    action = request.form["action"]
    if action == "save":
        store.update(draft_id, body=request.form["body"], title=request.form["title"])
    else:
        store.update(draft_id, status=action)
    return redirect(url_for("index", **request.args.to_dict()) + f"#d{draft_id}")


@app.get("/export.csv")
def export():
    f = {k: request.args.get(k) or None for k in ("client", "agent", "status")}
    rows = store.list_drafts(client=f["client"], agent=f["agent"], status=f["status"] or "approved")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "client", "agent", "kind", "title", "body", "when", "status"])
    for d in rows:
        w.writerow([d["id"], d["client"], d["agent"], d["kind"], d["title"], d["body"],
                    d["meta"].get("suggested_day") or d["meta"].get("send_timing", ""), d["status"]])
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=approved_drafts.csv"})


@app.get("/client/<slug>")
def client(slug: str):
    try:
        b = brands.load(slug)
    except FileNotFoundError:
        abort(404)
    history = store.geo_history(slug)
    return render_template(
        "client.html",
        b=b,
        geo=history[-1]["detail"] if history else None,
        history=history[-12:],
        docs=b.docs(),
        voice=b.voice(),
        runs=store.list_runs(slug),
        pending=len(store.list_drafts(client=slug, status="pending")),
    )


@app.get("/client/<slug>/doc/<name>")
def doc(slug: str, name: str):
    docs = brands.load(slug).docs()
    if name not in docs:
        abort(404)
    return render_template("doc.html", slug=slug, name=name, text=docs[name])


@app.post("/client/<slug>/run")
def run_client(slug: str):
    chosen = [a for a in request.form.getlist("agents") if a in AGENTS] or list(AGENTS)
    job_id = _start_job(f"Run {', '.join(AGENT_LABELS[a] for a in chosen)} for {slug}",
                        lambda log: run_agents([slug], chosen, log=log),
                        url_for("index", client=slug))
    return redirect(url_for("job", job_id=job_id))


@app.route("/client/<slug>/voice", methods=["GET", "POST"])
def voice_page(slug: str):
    b = brands.load(slug)
    error = ""
    if request.method == "POST":
        samples = request.form.get("samples", "")
        try:
            llm.reset_usage()
            voice.learn(b, samples)
            return redirect(url_for("client", slug=slug) + "#voice")
        except (ValueError, llm.AgentError) as e:
            error = str(e)
    existing = (b.folder / "voice_samples.txt")
    return render_template("voice.html", b=b, error=error,
                           samples=existing.read_text(encoding="utf-8") if existing.exists() else "")


@app.route("/onboard", methods=["GET", "POST"])
def onboard_page():
    if request.method == "GET":
        return render_template("onboard.html")
    url = request.form["url"].strip()
    slug = onboarding.slugify(request.form.get("slug", "")) if request.form.get("slug") else ""
    city = request.form.get("city", "").strip()

    def work(log):
        llm.reset_usage()
        made = onboarding.onboard(url, slug=slug, city=city, log=log)
        log(f"Estimated cost: ${llm.usage_summary()['cost_usd']:.2f}")
        return made

    # The job thread has no request context, so build the result link without url_for.
    job_id = _start_job(f"Onboard {url}", work, lambda made: f"/client/{made}")
    return redirect(url_for("job", job_id=job_id))


@app.get("/job/<job_id>")
def job(job_id: str):
    j = _jobs.get(job_id) or abort(404)
    return render_template("job.html", j=j)


if __name__ == "__main__":
    app.run(debug=False, port=5000)
