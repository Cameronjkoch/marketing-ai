# Growth log

One line per run, newest last.

2026-12-09 18:49 SOCIAL 2 drafts saved to growth/outbox/2026-12-09-social.json (IG page title tip, LinkedIn how the free check works). GROWTH_API_TOKEN missing and ravenmarkx.com + app.ravenmarkx.com blocked by this session's network, so nothing was sent to the API
2026-12-09 18:59 SOCIAL stopped, API returned 404 on /api/growth/status with the session GROWTH_API_TOKEN (set, 43 chars). Token on Render is missing, under 24 chars, or does not match. No new drafts made. The 2 drafts from the 18:49 run are still waiting in growth/outbox/2026-12-09-social.json
2026-12-09 19:48 BUILD jobs now wait in line instead of a 409 (one active job per customer), test added, 55 tests pass, pushed 688bd30, /healthz ok after deploy
2026-12-09 20:41 CONTENT stopped, /api/growth/status still returns 404 with the session GROWTH_API_TOKEN (set, 43 chars), same as 18:59. Token on Render is missing, under 24 chars, or does not match. No blog post or newsletter made
2026-12-09 21:52 BUILD newsletter images now go out as email attachments (SMTP and Resend), blocked over 10 MB total, 3 tests added, 61 tests pass, pushed 364e20b, /healthz ok after deploy
2026-12-09 22:41 QA 3 issues added to backlog (admin sign-in box shown to all visitors on /login, app robots.txt redirects to login, "agent" jargon on landing page). ravenmarkx.com, /free-check, /healthz, /login, /signup all 200 under 1s, healthz ok, no broken links
