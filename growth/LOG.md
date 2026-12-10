# Growth log

One line per run, newest last.

2026-12-09 18:49 SOCIAL 2 drafts saved to growth/outbox/2026-12-09-social.json (IG page title tip, LinkedIn how the free check works). GROWTH_API_TOKEN missing and ravenmarkx.com + app.ravenmarkx.com blocked by this session's network, so nothing was sent to the API
2026-12-09 18:59 SOCIAL stopped, API returned 404 on /api/growth/status with the session GROWTH_API_TOKEN (set, 43 chars). Token on Render is missing, under 24 chars, or does not match. No new drafts made. The 2 drafts from the 18:49 run are still waiting in growth/outbox/2026-12-09-social.json
2026-12-09 19:48 BUILD jobs now wait in line instead of a 409 (one active job per customer), test added, 55 tests pass, pushed 688bd30, /healthz ok after deploy
2026-12-09 20:41 CONTENT stopped, /api/growth/status still returns 404 with the session GROWTH_API_TOKEN (set, 43 chars), same as 18:59. Token on Render is missing, under 24 chars, or does not match. No blog post or newsletter made
2026-12-09 21:52 BUILD newsletter images now go out as email attachments (SMTP and Resend), blocked over 10 MB total, 3 tests added, 61 tests pass, pushed 364e20b, /healthz ok after deploy
2026-12-09 22:41 QA 3 issues added to backlog (admin sign-in box shown to all visitors on /login, app robots.txt redirects to login, "agent" jargon on landing page). ravenmarkx.com, /free-check, /healthz, /login, /signup all 200 under 1s, healthz ok, no broken links
2026-12-09 23:43 BUILD app now serves a real robots.txt (allows /free-check and /signup, disallows the rest) instead of a 302 to /login, test added, 62 tests pass, pushed 97c6230, /healthz ok and live robots.txt verified after deploy. Skipped top backlog item (admin box on /login), it touches sign-in so it's Cameron's call
2026-12-10 00:41 BUILD test added that every customer page (home, week, billing, scheduled, business, voice) loads for a signed-in customer and shows no AI jargon (agent, GEO, LLM), all clean today, 69 tests pass, pushed 8600607, /healthz ok after deploy. Skipped two items above it (admin box on /login is sign-in code, landing page copy isn't in this repo)
2026-12-10 01:41 BUILD free check report now ends the fixes list with one plain sentence on what Ravenmark would do first (based only on the top website fix, and says Ravenmark drafts it only for page title and business schema, which the visibility agent really does), 2 tests added, 71 tests pass, pushed 9efab18, one 502 during the deploy swap then /healthz ok
2026-12-10 02:52 BUILD growth draft cards now list meta.sources (http links open in a new tab, anything else shown as plain text, image_idea was already shown), test added, 72 tests pass, pushed 1e03e1f, /healthz ok after deploy
