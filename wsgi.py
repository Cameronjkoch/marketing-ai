"""Entry point for the hosted app (gunicorn wsgi:app).

Run with exactly ONE worker process. Background jobs, the email scheduler and the
login rate limit live in memory, so two workers would double-send scheduled emails.
Use threads for concurrency instead:  gunicorn --workers 1 --threads 8 wsgi:app
"""
import faulthandler
import sys

# A hard crash prints every thread's stack to the logs.
faulthandler.enable(file=sys.stderr)
print("[boot] importing app", flush=True)

from marketing_ai.dashboard import app, start_scheduler  # noqa: E402

# Don't start background threads here. Newer gunicorn imports this file in the master process and
# then forks the worker, and threads running at fork time can leave the worker stuck on a lock.
# The dashboard starts the scheduler on the worker's first request instead (see _ensure_scheduler).
print("[boot] app imported", flush=True)
_ = start_scheduler
