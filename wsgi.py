"""Entry point for the hosted app (gunicorn wsgi:app).

Run with exactly ONE worker process. Background jobs, the email scheduler and the
login rate limit live in memory, so two workers would double-send scheduled emails.
Use threads for concurrency instead:  gunicorn --workers 1 --threads 8 wsgi:app
"""
import faulthandler
import sys

# Diagnostics: print every thread's stack to the logs 60s after boot and every 5 minutes after,
# so a freeze shows exactly where it is stuck. Runs outside Python, so it works even if Python is blocked.
faulthandler.enable(file=sys.stderr)
faulthandler.dump_traceback_later(60, repeat=False, file=sys.stderr)
print("[boot] importing app", flush=True)

from marketing_ai.dashboard import app, start_scheduler  # noqa: E402

print("[boot] app imported, starting scheduler", flush=True)
start_scheduler()
print("[boot] scheduler started", flush=True)
faulthandler.dump_traceback_later(300, repeat=True, file=sys.stderr)
