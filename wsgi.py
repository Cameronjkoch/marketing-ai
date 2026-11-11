"""Entry point for the hosted app (gunicorn wsgi:app).

Run with exactly ONE worker process. Background jobs, the email scheduler and the
login rate limit live in memory, so two workers would double-send scheduled emails.
Use threads for concurrency instead:  gunicorn --workers 1 --threads 8 wsgi:app
"""
from marketing_ai.dashboard import app, start_scheduler

start_scheduler()
