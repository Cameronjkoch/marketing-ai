# Learnings

What Cameron approves and rejects, and what that means for the next drafts. REVIEW keeps this short.

## Feedback so far (as of 2026-12-29 07:41)
- 0 approvals and 0 rejections after nineteen days. Outreach goes out on auto send, so only social, blog, newsletter and listing drafts wait. 61 pending (16, 17, 43, 44, 53, 54, 63, 73-76, 102-105, 132-134, 171, 197-199, 225-227, 253-255, 281-283, 305-307, 321-323, 334-336, 347-349, 360-362, 373-375, 386-388, 399-401, 411-413, 424-426). The 2 `approved` in drafts_by_status are the cut off sends 122 and 358, not real approvals. No taste signal yet, so keep variety, and avoid topics already pending (page titles, FAQs, search descriptions, home page clarity, fact check false alarms, sites that disagree with themselves, checking AI-written copy, business schema, free check question wording, tap-to-call links, wrong Google hours, failed test emails, how the free check works step by step, hours saved as pictures, About pages, one page per product or service, free check honesty fixes, Facebook page as a website, finding what customers search for, Co. vs Company name matching, PDF links read as pages, image alt text, answering reviews, asking ChatGPT about your own business, the same listing everywhere, "two decades" as a made-up number, saying where you work, old holiday hours and dates, and llms.txt are covered).
- Pending is OVER the 15 limit. SOCIAL and CONTENT make one draft at most until Cameron catches up, and say so in REPORT.md.
- Funnel: first free check ever landed between 12-27 07:41 and 12-28 07:42 (free_checks_total 0 to 1, free_check_emails_7d 1), after 327 emails over eighteen days. No second one by 12-29 (337 sent). Status can't say who or from where, and it may be a test. Asked Cameron 12-28 and 12-29. One result is not a trend, so don't rewrite the email to chase it. Signups 5 (1 in 7 days, real or test unknown, asked 12-27). Deliverability is still the main unknown, and Cameron hasn't answered the Gmail/Outlook placement test ask (top item in REPORT.md since 12-16).
- paying_or_trialing went 1 to 0 on 12-18 and has stayed 0. Status can't say which account. Flagged twice, only raise again if it changes.
- Public DNS checked 12-16: DMARC p=none on ravenmarkx.com, DKIM at resend._domainkey, SPF and MX on send.ravenmarkx.com. Records exist, placement still unknown.
- Can't see opens, replies, bounces or spam placement from the status API.
- A send that fails goes back to `approved` with no sent_at and is never retried. Status `failed_sends` lists every one (since 6e0ce0a). On 12-24 to 12-26 it held 122 (since 12-13 10:49) and 358 (queued 12-23 16:44:31, cut off at 16:45:35), both "Sending was interrupted when the app closed", which the app writes at startup for a send left mid-way. So both were app restarts mid-send, and may or may not have gone out. Cause of the restart is unknown (no Render logs). render.yaml has no buildFilter, so every push redeploys, growth LOG pushes included. Proposed a growth/ ignore filter to Cameron 12-24.
- Runs can vanish (12-14 18:41 to 12-15 01:41 left nothing). 12-15 07:41 to 12-29 06:41 had every run. REVIEW checks `git log` for gaps and tells Cameron only when there is one.

## Outreach
- The daily cap is 25 and is shared by all OUTREACH runs. Check `outreach_sent_today` first. When the cap is hit, do a BUILD instead of writing emails that can't send.
- One OUTREACH batch per hour slot. If the slot already ran, skip. 12-28 ran 1 checked lead per slot, 10 sent, 0 skipped.
- After POSTing, GET status until the email shows sent_at (or lands in failed_sends) before committing and pushing, so the run never pushes a redeploy while its own send is in flight, and the LOG line says sent or cut off.
- Spread wins. The first 25 covered 24 states and about 25 different trades, with 0 skipped as already contacted.
- Day pattern: batches of 1 to 6 checked leads. 12-16 to 12-18 hit the 25 cap by 15:41. 12-19 ran batches of 1 to 3 and sent 21. 12-20 ran 1 to 2 per slot and sent 13, 12-21 and 12-22 ran 1 per slot and sent 10 each, as more states and trades fall inside the 3 day window. Fewer checked leads beats filling the cap.
- Good observations were concrete and checkable on the homepage (city missing from the title, no FAQ page, leftover template text, two different sets of hours, broken About link).

## API and token
- When /api/growth/status returns 404 with a set token, the Render value is the problem. Log it once per run, don't retry in a loop, and still do work that doesn't need the API.
- Funnel `signups_total` counts every user row, test accounts included. Don't present it as real customers.

## BUILD
- Small free check fixes with a failing test first have worked every time. Every deploy came back healthy, sometimes after a brief 502 during the swap.
- The local clone's master is often a stale shallow snapshot, so `git pull` fails with "divergent branches" (seen again 12-19 and on most runs 12-22/23; a fetched shallow master can look like unrelated history). With a clean tree and nothing local to keep, `git fetch origin master` then `git reset --hard origin/master` fixes it.
- LISTINGS: There's An AI For That has no free listing ($49 minimum). Prefer free directories first.
- BUILD-safe backlog items ran out on 12-12. BUILD has been finding its own fixes, now also on the fact check (verify.py) and the growth API, not only the free check. Singular and plural wording (12-21 to 12-23) and fact check hours formats (12-23 to 12-24: 9-9, until/through, noon-6, 12 noon) and blank synonyms for phone and hours (12-25 04:41 to 06:41) are all nearly mined out, and so are free check name spellings (A1/A-1, +/and, St./Saint, Mt./Mount, 1st/First, HiTech, 12-26 02:41 to 06:41) and number words (decades, 1M, '98, 12-25 22:41 to 12-26 01:41). Prefer real behavior bugs (wrong matches, false warnings, failed sends) next.
