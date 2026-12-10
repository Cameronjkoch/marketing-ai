# Backlog

Top unchecked item gets built next. REVIEW re-ranks this daily. Cameron can add or reorder anything.

Re-ranked by REVIEW 2026-12-10 07:41. Both open items need Cameron (sign-in code, landing site outside this repo), so BUILD keeps finding and adding its own small fixes.

- [ ] (QA 2026-12-09 22:41) Every stranger on https://app.ravenmarkx.com/login sees an "Admin password" box and a "Sign in as admin" button (login.html shows it whenever APP_PASSWORD is set). It looks odd to customers and invites guessing. Hide it behind a non-public path or query flag. Touches sign-in handling, so BUILD can't do this. Cameron's call.
- [ ] (QA 2026-12-09 22:41) Landing page https://ravenmarkx.com uses the word "agent" on customer copy ("A1 Visibility agent", "A2 Content agent", "A3 Ads agent", "All three agents every week" in both price cards). The landing site isn't in this repo, so Cameron edits it. Plain swap ideas: "Visibility check", "Post writer", "Ad writer".
- [x] (BUILD 2026-12-10 17:41) Growth API accepted an outreach draft to someone on Ravenmark's unsubscribed list (say, a newsletter opt-out who was never emailed by the agent). It could never send, so it sat pending in Cameron's queue. Skip it up front with reason "unsubscribed" (any letter case), add a test.
- [x] (BUILD 2026-12-10 11:41) Free check site audit only looks at /sitemap.xml, so a site whose sitemap lives elsewhere and is listed in robots.txt ("Sitemap: .../sitemap_index.xml") is told it has no sitemap and loses 5 points. Check the first Sitemap line in robots.txt before calling it missing, add a test.
- [x] (BUILD 2026-12-10 08:41) Site audit adds the <title> of inline SVG icons to the page title ("Joe's AC | Fort Worth HVACPhone icon"), so title_length can go over 60 and the free check takes off "Title and meta" points and tells the owner to fix a title that's fine. Ignore <title> inside <svg>, add a test.
- [x] (BUILD 2026-12-10 06:41) Free check site audit compares hosts exactly, so for a site typed as `example.com` whose links point to `https://www.example.com/...` (or the reverse), it misses the linked FAQ page and counts 0 internal links, which lowers the score and says "none on the homepage or a linked FAQ page". Treat www and non-www (any letter case) as the same site in audit() and crawl(), and add a test.
- [x] (BUILD 2026-12-10 05:41) robots.txt check behind the free check's "AI crawlers allowed" score missed lowercase bot names (`User-agent: gptbot`) and called a bot blocked by `User-agent: *` even when the site gave it its own group that allows it. Match names in any case, let a bot's own group win, add a test.
- [x] (BUILD 2026-12-10 04:41) Growth API let two outreach drafts to the same address in one POST both through (already_contacted only checked the database). Dedupe within the call too, case-insensitive, and add a test.
- [x] (BUILD 2026-12-10 03:41) Site check report (/check/<id>, admin) says answers came from "Claude with live web search", but geo.py only asks a ChatGPT model on Azure. Name the AI from the answers themselves and add a test.
- [x] (QA 2026-12-09 22:41) https://app.ravenmarkx.com/robots.txt returns 302 to /login instead of a robots file. Serve a small robots.txt (allow /free-check, disallow the rest) and add a test.
- [x] Only one agent job can run at a time across ALL customers (`_start_job` returns 409). Queue jobs instead of refusing them, so two customers clicking at once both get served. Add a test.
- [x] Images uploaded on email drafts aren't attached to the email yet (drafts.html says "Not added to emails yet"). Attach them (inline or as attachments) when sending, with a size check.
- [x] Add a test for every customer page (`my_home.html`, drafts, calendar, account) that checks it loads for a signed-in customer and shows no AI jargon ("agent", "GEO", "LLM").
- [x] Free check report: after the result, show one plain sentence on what Ravenmark would do first for this business, based only on the audit findings.
- [x] Growth drafts: show `meta.image_idea` and `meta.sources` on the draft card so Cameron can see where claims came from.
