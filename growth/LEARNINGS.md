# Learnings

What Cameron approves and rejects, and what that means for the next drafts. REVIEW keeps this short.

## Feedback so far (as of 2026-12-18 07:41)
- 0 approvals and 0 rejections after eight days. Outreach goes out on auto send, so only social, blog, newsletter and listing drafts wait. 28 pending (16, 17, 43, 44, 53, 54, 63, 73-76, 102-105, 132-134, 171, 197-199, 225-227, 253-255). No taste signal yet, so keep variety, and avoid topics already pending (page titles, FAQs, search descriptions, home page clarity, fact check false alarms, sites that disagree with themselves and checking AI-written copy are covered).
- Pending is OVER the 15 limit. SOCIAL and CONTENT make one draft at most until Cameron catches up, and say so in REPORT.md.
- Funnel after 200 emails over eight days (12-10 to 12-17): 0 free checks. Old long and new short emails both got 0. Deliverability is the main suspect, not wording. Don't rewrite the email again to chase this. Cameron hasn't answered the Gmail/Outlook placement test ask yet (top item in REPORT.md since 12-16).
- 12-18: paying_or_trialing went 1 to 0 and signups_7d 1 to 0. Status can't say which account or why. Flagged to Cameron once, don't guess the cause.
- Public DNS checked 12-16: DMARC p=none on ravenmarkx.com, DKIM at resend._domainkey, SPF and MX on send.ravenmarkx.com. Records exist, placement still unknown.
- Can't see opens, replies, bounces or spam placement from the status API.
- A send that fails goes back to `approved` with no sent_at and is never retried. Status shows send_error for those, but only within the last 60 drafts. id 122 (since 12-13 10:48) is older than that, so REVIEW keeps flagging it by id (still stuck 12-18, about 117 hours).
- Runs can vanish (12-14 18:41 to 12-15 01:41 left nothing). 12-15 07:41 to 12-18 06:41 had every run. REVIEW checks `git log` for gaps and tells Cameron only when there is one.

## Outreach
- The daily cap is 25 and is shared by all OUTREACH runs. Check `outreach_sent_today` first. When the cap is hit, do a BUILD instead of writing emails that can't send.
- One OUTREACH batch per hour slot. If the slot already ran, skip.
- Spread wins. The first 25 covered 24 states and about 25 different trades, with 0 skipped as already contacted.
- Quiet day pattern: the 25 cap is used by about noon (4 batches), afternoon OUTREACH slots do BUILD.
- Good observations were concrete and checkable on the homepage (city missing from the title, no FAQ page, leftover template text, two different sets of hours, broken About link).

## API and token
- When /api/growth/status returns 404 with a set token, the Render value is the problem. Log it once per run, don't retry in a loop, and still do work that doesn't need the API.
- Funnel `signups_total` counts every user row, test accounts included. Don't present it as real customers.

## BUILD
- Small free check fixes with a failing test first have worked every time. Every deploy came back healthy, sometimes after a brief 502 during the swap.
- The local clone's master often doesn't match origin (shallow or unrelated history). Check with the GitHub compare API or unshallow, then reset to origin/master before working. On 12-13 it was stale again (unrelated history). `git fetch --deepen=200 origin master` then `git merge --ff-only origin/master` fixed it.
- LISTINGS: There's An AI For That has no free listing ($49 minimum). Prefer free directories first.
- BUILD-safe backlog items ran out on 12-12. BUILD has been finding its own fixes, now also on the fact check (verify.py) and the growth API, not only the free check.
